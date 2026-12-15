"""Authenticated Telegram callback navigation backed by the SQLite store."""
import httpx

from .config import settings


def dashboard_text(section, store):
    if section == "performance":
        stats = store.performance()
        return (
            "📊 KINGS PERFORMANCE\n"
            f"Confirmed trades: {stats['trades']}\n"
            f"Wins: {stats['wins']} ({stats['win_rate']:.1f}%)\n"
            f"Losses: {stats['losses']} ({stats['loss_rate']:.1f}%)\n"
            f"Breakeven: {stats['breakeven']} ({stats.get('breakeven_rate', 0.0):.1f}%)\n"
            f"Invalidated opportunities: {stats.get('invalidated', 0)}\n"
            f"Expired opportunities: {stats.get('expired', 0)} "
            f"({stats.get('invalid_rate', 0.0):.1f}% invalid rate)\n"
            f"Realized P&L: {stats['realized_pnl']:.6f}\n"
            "Rates use confirmed, classified trade outcomes."
        )
    if section == "open":
        rows = store.trades(open_only=True)[:15]
        if not rows:
            return "📂 OPEN TRADES\nNo manually confirmed open trades."
        lines = ["📂 OPEN TRADES"]
        for row in rows:
            lines.append(
                f"#{row['id']} {row['symbol']} {row['side']} · "
                f"Entry {row['entry_price']} · SL {row['stop_price']} · "
                f"Remaining {row.get('remaining_quantity') or 'unknown'}"
            )
        return "\n".join(lines)
    rows = store.trades()[:15]
    if not rows:
        return "🗂 TRADE HISTORY\nNo manually recorded trades yet."
    lines = ["🗂 TRADE HISTORY"]
    for row in rows:
        lines.append(
            f"#{row['id']} {row['symbol']} {row['side']} · {row['status']} · "
            f"{row.get('outcome') or 'OUTCOME PENDING'} · "
            f"P&L {float(row.get('realized_pnl') or 0):.6f}"
        )
    return "\n".join(lines)


async def handle_update(update, store):
    callback = update.get("callback_query")
    if not isinstance(callback, dict):
        return {"ok": True, "ignored": True}
    data = callback.get("data", "")
    section = data.partition(":")[2]
    if data.partition(":")[0] != "dash" or section not in {"open", "history", "performance"}:
        section = "history"
    message = callback.get("message") or {}
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    if (
        chat_id is None
        or not settings.telegram_bot_token
        or str(chat_id) != str(settings.telegram_chat_id)
    ):
        return {"ok": False, "reason": "Telegram callback chat is unauthorized or incomplete."}
    base = f"https://api.telegram.org/bot{settings.telegram_bot_token}"
    keyboard = {"inline_keyboard": [[
        {"text": "Open trades", "callback_data": "dash:open"},
        {"text": "History", "callback_data": "dash:history"},
        {"text": "Performance", "callback_data": "dash:performance"},
    ]]}
    async with httpx.AsyncClient(timeout=10) as client:
        answer_id = callback.get("id")
        if answer_id:
            await client.post(f"{base}/answerCallbackQuery", json={"callback_query_id": answer_id})
        response = await client.post(
            f"{base}/sendMessage",
            json={"chat_id": chat_id, "text": dashboard_text(section, store), "reply_markup": keyboard},
        )
        response.raise_for_status()
        result = response.json()
        if not isinstance(result, dict) or result.get("ok") is not True:
            return {"ok": False, "reason": "Telegram rejected the dashboard response."}
    return {"ok": True, "section": section}
