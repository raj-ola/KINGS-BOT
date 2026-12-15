"""Authenticated Telegram dashboard and in-place callback navigation."""

import json

from .config import settings
from .notifications import answer_callback, edit_message, send_dashboard
from .telegram_formatting import (
    _performance_html,
    _safe,
    _number,
    dashboard_keyboard,
    dashboard_rich_buttons,
)

SECTIONS = {
    "main", "open", "active", "history", "performance", "engines", "signals",
}


def _parse_payload(row):
    payload = row.get("payload")
    if isinstance(payload, dict):
        return payload
    try:
        return json.loads(payload or "{}")
    except (TypeError, json.JSONDecodeError):
        return {}


def _layout(title, body, *, rich):
    if rich:
        return f"<h2>KINGS · {_safe(title)}</h2>{body}{dashboard_rich_buttons()}"
    return f"<b>KINGS · {_safe(title)}</b>\n\n{body}"


def _wrap(line, rich):
    return f"<p>{line}</p>" if rich else line


def _trade_rows(rows, *, open_only=False, rich=False):
    lines = []
    for row in rows[:12]:
        trade_id = row.get("id", "—")
        symbol = _safe(row.get("symbol", "UNKNOWN"))
        side = _safe(row.get("side", "UNKNOWN"))
        status = _safe(row.get("status", "UNKNOWN"))
        entry = _number(row.get("entry_price"))
        stop = _number(row.get("stop_price"))
        if open_only:
            remaining = row.get("remaining_quantity")
            lines.append(_wrap(
                f"#{trade_id} <b>{symbol} {side}</b> · OPEN\n"
                f"Entry {entry} · SL {stop} · Remaining {_number(remaining)}",
                rich,
            ))
        else:
            lines.append(_wrap(
                f"#{trade_id} <b>{symbol} {side}</b> · {status} · "
                f"{_safe(row.get('outcome') or 'OUTCOME PENDING')} · "
                f"Gross P&amp;L {_number(row.get('realized_pnl'), 6)}",
                rich,
            ))
    return lines


def _active_signal_rows(rows, *, rich=False):
    lines = []
    for row in rows[:12]:
        payload = _parse_payload(row)
        targets = payload.get("targets") or []
        target_text = " · ".join(f"TP{i}: {_number(value)}" for i, value in enumerate(targets[:3], 1))
        status = _safe(row.get("lifecycle_status", row.get("status", "ACTIVE")))
        line = (
            f"#{row.get('id', '—')} <b>{_safe(row.get('symbol', 'UNKNOWN'))} "
            f"{_safe(row.get('side', 'UNKNOWN'))}</b> · {status}\n"
            f"Entry {_number(payload.get('entry_low'))}–{_number(payload.get('entry_high'))} · "
            f"SL {_number(payload.get('stop'))}"
        )
        if target_text:
            line += f"\n{_safe(target_text)}"
        lines.append(_wrap(line, rich))
    return lines


def _engine_lines(stats, *, rich=False):
    by_engine = (stats or {}).get("by", {}).get("engine", {})
    if not by_engine:
        return [_wrap("No resolved engine outcomes yet.", rich)]
    lines = []
    for engine, row in sorted(by_engine.items()):
        denominator = int(row.get("resolved_outcomes") or 0)
        if denominator:
            lines.append(_wrap(
                f"<b>{_safe(engine)}</b> · n={denominator} · "
                f"Win {row.get('wins', 0)}/{denominator} ({row.get('win_rate', 0):.1f}%) · "
                f"Loss {row.get('loss_count', 0)}/{denominator} ({row.get('loss_rate', 0):.1f}%) · "
                f"Invalid {row.get('invalid', 0)}/{denominator} ({row.get('invalid_rate', 0):.1f}%)",
                rich,
            ))
        else:
            lines.append(_wrap(f"<b>{_safe(engine)}</b> · No resolved outcomes (n=0).", rich))
    return lines


def _performance_breakdown(stats, dimension, *, rich=False):
    rows = (stats or {}).get("by", {}).get(dimension, {})
    lines = [_wrap(f"<b>BY {dimension.upper()}</b>", rich)]
    if not rows:
        return lines + [_wrap("No resolved samples.", rich)]
    for label, item in sorted(rows.items()):
        denominator = int(item.get("resolved_outcomes") or 0)
        if denominator:
            lines.append(_wrap(
                f"<b>{_safe(label)}</b> · n={denominator} · "
                f"W {item.get('wins', 0)} · L {item.get('loss_count', 0)} · "
                f"Invalid {item.get('invalid', 0)}",
                rich,
            ))
        else:
            lines.append(_wrap(f"<b>{_safe(label)}</b> · n=0, no resolved outcomes", rich))
    return lines


def _signal_event_lines(events, *, rich=False):
    lines = []
    for event in events[:15]:
        try:
            snapshot = json.loads(event.get("snapshot_json") or "{}")
        except (TypeError, json.JSONDecodeError):
            snapshot = {}
        status = snapshot.get("lifecycle_status", event.get("event_type", "UPDATE"))
        lines.append(_wrap(
            f"#{event.get('signal_id', '—')} <b>{_safe(event.get('symbol', 'UNKNOWN'))} "
            f"{_safe(event.get('side', 'UNKNOWN'))}</b> · {_safe(str(event.get('event_type', 'UPDATE')).replace('_', ' '))}\n"
            f"Status {_safe(status)} · Rev {event.get('revision', '—')} · "
            f"Gen {event.get('generation', '—')} · {_safe(event.get('created_at', ''))}",
            rich,
        ))
    return lines


def dashboard_content(section, store):
    section = section if section in SECTIONS else "main"
    stats = store.performance()
    rich = False
    if section == "main":
        active = [row for row in store.recent_signals(limit=100)
                  if row.get("lifecycle_status") in {"ACTIVE", "WATCHING"}]
        opens = store.trades(open_only=True)
        denominator = int(stats.get("resolved_outcomes", stats.get("opportunities", 0)) or 0)
        body = [
            _wrap(f"Open trades: <b>{len(opens)}</b>", rich),
            _wrap(f"Active signals: <b>{len(active)}</b>", rich),
            _wrap(f"Resolved outcomes: <b>{denominator}</b>", rich),
            _wrap(f"Confirmed trades: <b>{stats.get('confirmed_trades', stats.get('trades', 0))}</b>", rich),
            _wrap("Choose a view below. Signal observations never imply an exchange fill.", rich),
        ]
        title = "MAIN DASHBOARD"
    elif section == "open":
        rows = store.trades(open_only=True)[:12]
        body = _trade_rows(rows, open_only=True, rich=rich) or [_wrap("No user-confirmed open trades.", rich)]
        title = "OPEN TRADES"
    elif section == "active":
        rows = [row for row in store.recent_signals(limit=100)
                if row.get("lifecycle_status") in {"ACTIVE", "WATCHING"}]
        body = _active_signal_rows(rows, rich=rich) or [_wrap("No active signal opportunities.", rich)]
        title = "ACTIVE SIGNALS"
    elif section == "history":
        rows = [row for row in store.trades() if row.get("status") == "CLOSED"][:12]
        body = _trade_rows(rows, rich=rich) or [_wrap("No confirmed closed trades.", rich)]
        title = "TRADE HISTORY"
    elif section == "performance":
        body = [_performance_html(stats, rich=rich)] + _performance_breakdown(stats, "symbol", rich=rich) + _performance_breakdown(stats, "side", rich=rich)
        title = "PERFORMANCE"
    elif section == "engines":
        body = _engine_lines(stats, rich=rich)
        title = "ENGINE PERFORMANCE"
    else:
        recent = getattr(store, "recent_signal_events", None)
        events = recent(limit=15) if callable(recent) else []
        body = _signal_event_lines(events, rich=rich) or [_wrap("No signal lifecycle history recorded.", rich)]
        title = "SIGNAL HISTORY"
    plain = _layout(title, "\n\n".join(body), rich=False)

    rich = True
    if section == "main":
        active = [row for row in store.recent_signals(limit=100)
                  if row.get("lifecycle_status") in {"ACTIVE", "WATCHING"}]
        opens = store.trades(open_only=True)
        denominator = int(stats.get("resolved_outcomes", stats.get("opportunities", 0)) or 0)
        body = [
            _wrap(f"Open trades: <b>{len(opens)}</b>", rich),
            _wrap(f"Active signals: <b>{len(active)}</b>", rich),
            _wrap(f"Resolved outcomes: <b>{denominator}</b>", rich),
            _wrap(f"Confirmed trades: <b>{stats.get('confirmed_trades', stats.get('trades', 0))}</b>", rich),
            _wrap("Choose a view below. Signal observations never imply an exchange fill.", rich),
        ]
    elif section == "open":
        rows = store.trades(open_only=True)[:12]
        body = _trade_rows(rows, open_only=True, rich=rich) or [_wrap("No user-confirmed open trades.", rich)]
    elif section == "active":
        rows = [row for row in store.recent_signals(limit=100)
                if row.get("lifecycle_status") in {"ACTIVE", "WATCHING"}]
        body = _active_signal_rows(rows, rich=rich) or [_wrap("No active signal opportunities.", rich)]
    elif section == "history":
        rows = [row for row in store.trades() if row.get("status") == "CLOSED"][:12]
        body = _trade_rows(rows, rich=rich) or [_wrap("No confirmed closed trades.", rich)]
    elif section == "performance":
        body = [_performance_html(stats, rich=rich)] + _performance_breakdown(stats, "symbol", rich=rich) + _performance_breakdown(stats, "side", rich=rich)
    elif section == "engines":
        body = _engine_lines(stats, rich=rich)
    else:
        recent = getattr(store, "recent_signal_events", None)
        events = recent(limit=15) if callable(recent) else []
        body = _signal_event_lines(events, rich=rich) or [_wrap("No signal lifecycle history recorded.", rich)]
    rich_html = _layout(title, "".join(body), rich=True)
    return plain, rich_html


def dashboard_text(section, store):
    return dashboard_content(section, store)[0]


async def handle_update(update, store):
    callback = update.get("callback_query")
    if isinstance(callback, dict):
        data = callback.get("data")
        valid_data = isinstance(data, str) and len(data.encode("utf-8")) <= 64
        section = data.partition(":")[2] if valid_data else ""
        if not valid_data or data.partition(":")[0] != "dash":
            await answer_callback(callback.get("id"), text="Unknown dashboard action.")
            return {"ok": False, "reason": "Unknown dashboard action."}
        if section not in SECTIONS:
            await answer_callback(callback.get("id"), text="Unknown dashboard view.")
            return {"ok": False, "reason": "Unknown dashboard view."}
        message = callback.get("message") or {}
        chat = message.get("chat") or {}
        chat_id = chat.get("id")
        message_id = message.get("message_id")
        if (
            chat_id is None
            or message_id is None
            or not settings.telegram_bot_token
            or not settings.telegram_chat_id
            or str(chat_id) != str(settings.telegram_chat_id)
        ):
            await answer_callback(callback.get("id"), text="This dashboard is not authorized here.")
            return {"ok": False, "reason": "Telegram callback chat is unauthorized or incomplete."}
        await answer_callback(callback.get("id"))
        plain, rich_html = dashboard_content(section, store)
        edited = await edit_message(
            chat_id,
            message_id,
            plain,
            rich_html=rich_html,
            reply_markup=dashboard_keyboard(),
        )
        return {"ok": bool(edited), "section": section}

    message = update.get("message")
    if not isinstance(message, dict):
        return {"ok": True, "ignored": True}
    text = message.get("text", "")
    command = text.split(maxsplit=1)[0].split("@", 1)[0] if isinstance(text, str) and text else ""
    if command not in {"/start", "/dashboard"}:
        return {"ok": True, "ignored": True}
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    sender = message.get("from") or {}
    if (
        chat_id is None
        or not settings.telegram_bot_token
        or not settings.telegram_chat_id
        or str(chat_id) != str(settings.telegram_chat_id)
        or (chat.get("type") == "private" and sender.get("id") is not None and str(sender["id"]) != str(chat_id))
    ):
        return {"ok": False, "reason": "Telegram dashboard chat is unauthorized."}
    plain, rich_html = dashboard_content("main", store)
    sent = await send_dashboard(plain, rich_html)
    return {"ok": bool(sent), "section": "main"}
