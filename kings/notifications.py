import httpx
from .config import settings

async def notify(message: str):
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        return False
    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.post(url, json={"chat_id": settings.telegram_chat_id,
                                         "text": message, "disable_web_page_preview": True})
        r.raise_for_status()
    return True
