"""Outbound-only Telegram callback polling for deployments without a public webhook."""
import asyncio
import logging

import httpx

from .config import settings
from .telegram_ui import handle_update

log = logging.getLogger("kings.telegram.polling")


class TelegramUpdatePoller:
    def __init__(self, store):
        self.store = store

    async def run(self):
        if not settings.telegram_bot_token:
            return
        base = f"https://api.telegram.org/bot{settings.telegram_bot_token}"
        offset = None
        async with httpx.AsyncClient(timeout=30) as client:
            try:
                info = await client.get(f"{base}/getWebhookInfo", timeout=10)
                info.raise_for_status()
                if info.json().get("result", {}).get("url"):
                    log.error("Telegram polling disabled because a webhook is configured.")
                    return
            except (httpx.HTTPError, ValueError, AttributeError) as exc:
                log.warning("Could not check Telegram webhook state (%s).", type(exc).__name__)
                return

            while True:
                try:
                    response = await client.get(
                        f"{base}/getUpdates",
                        params={
                            "timeout": 20,
                            "allowed_updates": '["callback_query","message"]',
                            **({"offset": offset} if offset is not None else {}),
                        },
                        timeout=25,
                    )
                    response.raise_for_status()
                    payload = response.json()
                    if payload.get("ok") is not True:
                        raise ValueError("Telegram rejected the getUpdates request.")
                    for update in payload.get("result", []):
                        update_id = update.get("update_id")
                        if not isinstance(update_id, int):
                            continue
                        offset = update_id + 1
                        if self.store.telegram_update_processed(update_id):
                            continue
                        try:
                            result = await handle_update(update, self.store)
                            if result.get("ok"):
                                self.store.claim_telegram_update(update_id)
                        except (httpx.HTTPError, ValueError, KeyError) as exc:
                            log.warning("Telegram callback handling failed (%s).", type(exc).__name__)
                except asyncio.CancelledError:
                    raise
                except (httpx.HTTPError, ValueError, TypeError, AttributeError) as exc:
                    log.warning("Telegram callback polling failed (%s).", type(exc).__name__)
                    await asyncio.sleep(5)
