"""Telegram delivery helper with explicit API-level success validation."""
import logging

import httpx

from .config import settings

log = logging.getLogger("kings.notifications")


async def notify(message: str, reply_markup=None) -> bool:
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        return False
    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            payload = {
                    "chat_id": settings.telegram_chat_id,
                    "text": message,
                    "disable_web_page_preview": True,
                }
            if reply_markup:
                payload["reply_markup"] = reply_markup
            response = await client.post(
                url,
                json=payload,
            )
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict) or payload.get("ok") is not True:
                log.warning("Telegram API did not confirm message delivery.")
                return False
        return True
    except (httpx.HTTPError, ValueError) as exc:
        # Never log the request URL, bot token, chat ID or response body.
        log.warning("Telegram delivery failed (%s).", type(exc).__name__)
        return False
