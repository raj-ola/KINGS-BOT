"""Secure Telegram delivery with Rich Message and legacy HTML fallback."""

import logging

import httpx

from .config import settings
from .telegram_formatting import dashboard_keyboard

log = logging.getLogger("kings.notifications")


def _api_base():
    return f"https://api.telegram.org/bot{settings.telegram_bot_token}"


def _api_ok(response, payload):
    try:
        response.raise_for_status()
    except httpx.HTTPError:
        return False
    return isinstance(payload, dict) and payload.get("ok") is True


def _rich_method_unavailable(response, payload):
    if response.status_code in (404, 405):
        return True
    if not isinstance(payload, dict):
        return False
    description = str(payload.get("description", "")).lower()
    return (
        payload.get("error_code") in (404, 405)
        or "method not found" in description
        or "unknown method" in description
        or "rich messages are not supported" in description
    )


async def telegram_request(method, payload):
    """Call one Bot API method without ever logging URLs, bodies, or IDs."""
    try:
        async with httpx.AsyncClient(timeout=12) as client:
            response = await client.post(f"{_api_base()}/{method}", json=payload)
        try:
            result = response.json()
        except ValueError:
            result = None
        return response, result
    except httpx.HTTPError as exc:
        log.warning("Telegram %s request failed (%s).", method, type(exc).__name__)
        return None, None


async def _send_message(message, reply_markup=None, parse_mode=None):
    payload = {
        "chat_id": settings.telegram_chat_id,
        "text": message,
        "disable_web_page_preview": True,
    }
    if parse_mode:
        payload["parse_mode"] = parse_mode
    if reply_markup:
        payload["reply_markup"] = reply_markup
    response, result = await telegram_request("sendMessage", payload)
    if (
        reply_markup
        and response is not None
        and not _api_ok(response, result)
        and isinstance(result, dict)
        and "style" in str(result.get("description", "")).lower()
    ):
        payload["reply_markup"] = _without_button_styles(reply_markup)
        response, result = await telegram_request("sendMessage", payload)
    if response is None or not _api_ok(response, result):
        log.warning("Telegram legacy message delivery was not confirmed.")
        return False, result
    return True, result


def _without_button_styles(markup):
    return {
        **markup,
        "inline_keyboard": [
            [{key: value for key, value in button.items() if key != "style"} for button in row]
            for row in markup.get("inline_keyboard", [])
        ],
    }


async def notify(
    message: str, reply_markup=None, *, rich_html=None, parse_mode=None,
    retention_store=None, retention_category=None, retention_group=None,
) -> bool:
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        return False
    if retention_category is not None:
        # Use sendMessage for retained notices because its response includes the
        # message_id required by Telegram's deleteMessage method.
        sent, result = await _send_message(message, reply_markup, parse_mode=parse_mode)
        if sent:
            response_message = result.get("result") if isinstance(result, dict) else None
            message_id = response_message.get("message_id") if isinstance(response_message, dict) else None
            record = getattr(retention_store, "record_telegram_message_for_retention", None)
            if isinstance(message_id, int) and not isinstance(message_id, bool) and callable(record):
                try:
                    record(
                        settings.telegram_chat_id,
                        message_id,
                        retention_category,
                        retention_group=retention_group,
                    )
                except Exception:
                    log.exception("Could not register a Telegram message for scheduled deletion.")
            else:
                log.warning("Telegram message was sent without a deletion record.")
        return sent
    if rich_html:
        response, result = await telegram_request(
            "sendRichMessage",
            {
                "chat_id": settings.telegram_chat_id,
                "rich_message": {"html": rich_html},
            },
        )
        if response is not None and _api_ok(response, result):
            return True
        if response is None:
            return False
        if response is not None and not _rich_method_unavailable(response, result):
            log.warning("Telegram Rich Message delivery was rejected; legacy fallback was not attempted.")
            return False
        log.info("Telegram Rich Messages are unavailable; using HTML message fallback.")
    sent, _ = await _send_message(message, reply_markup, parse_mode=parse_mode)
    return sent


async def delete_message(chat_id, message_id):
    """Delete one previously tracked outgoing bot message without logging IDs."""
    if not settings.telegram_bot_token:
        return False
    response, result = await telegram_request(
        "deleteMessage", {"chat_id": chat_id, "message_id": message_id}
    )
    if response is not None and _api_ok(response, result):
        return True
    description = str(result.get("description", "")).lower() if isinstance(result, dict) else ""
    if "message to delete not found" in description:
        return True
    log.warning("Telegram scheduled message deletion failed; it will be retried.")
    return False


async def edit_message(chat_id, message_id, message, *, rich_html=None, reply_markup=None):
    """Edit the dashboard in place, with a legacy edit fallback."""
    if not settings.telegram_bot_token:
        return False
    if rich_html:
        response, result = await telegram_request(
            "editMessageText",
            {
                "chat_id": chat_id,
                "message_id": message_id,
                "rich_message": {"html": rich_html},
            },
        )
        if response is not None and _api_ok(response, result):
            return True
        if response is not None and isinstance(result, dict):
            description = str(result.get("description", "")).lower()
            if "message is not modified" in description:
                return True
            rich_unsupported = _rich_method_unavailable(response, result) or (
                "rich_message" in description and "can't be used" in description
            )
            if not rich_unsupported:
                log.warning("Telegram dashboard edit was rejected.")
                return False
    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": message,
        "parse_mode": "HTML",
        "reply_markup": reply_markup or dashboard_keyboard(),
    }
    response, result = await telegram_request("editMessageText", payload)
    if (
        response is not None
        and not _api_ok(response, result)
        and isinstance(result, dict)
        and "style" in str(result.get("description", "")).lower()
    ):
        payload["reply_markup"] = _without_button_styles(payload["reply_markup"])
        response, result = await telegram_request("editMessageText", payload)
    if response is not None and _api_ok(response, result):
        return True
    if isinstance(result, dict) and "message is not modified" in str(result.get("description", "")).lower():
        return True
    log.warning("Telegram legacy dashboard edit was not confirmed.")
    return False


async def answer_callback(callback_query_id, *, text=None):
    if not settings.telegram_bot_token or not callback_query_id:
        return False
    payload = {"callback_query_id": callback_query_id}
    if text:
        payload["text"] = text[:180]
    response, result = await telegram_request("answerCallbackQuery", payload)
    return response is not None and _api_ok(response, result)


async def send_dashboard(message, rich_html):
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        return False
    return await notify(
        message,
        dashboard_keyboard(),
        rich_html=rich_html,
        parse_mode="HTML",
    )
