"""Authenticated Telegram dashboard and in-place callback navigation."""

import json
import re

from .config import settings
from .notifications import answer_callback, edit_message, notify, send_dashboard
from .telegram_formatting import (
    _performance_html,
    _safe,
    _number,
    dashboard_keyboard,
    dashboard_rich_buttons,
    trade_event_message,
)

SECTIONS = {
    "main", "open", "active", "history", "performance", "engines", "edge", "signals",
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
        trade_denominator = int(row.get("trade_outcomes", row.get("resolved_outcomes", 0)) or 0)
        opportunity_denominator = int(row.get("opportunities") or 0)
        if trade_denominator:
            lines.append(_wrap(
                f"<b>{_safe(engine)}</b> · confirmed outcomes n={trade_denominator} · "
                f"Win {row.get('wins', 0)}/{trade_denominator} ({row.get('win_rate', 0):.1f}%) · "
                f"Loss {row.get('losses', 0)}/{trade_denominator} ({row.get('loss_rate', 0):.1f}%) · "
                f"BE {row.get('breakeven', 0)}/{trade_denominator} ({row.get('breakeven_rate', 0):.1f}%) · "
                f"Invalid opportunities {row.get('invalid', 0)}/{opportunity_denominator} "
                f"({row.get('invalid_rate', 0):.1f}%)",
                rich,
            ))
        else:
            lines.append(_wrap(
                f"<b>{_safe(engine)}</b> · No confirmed trade outcomes (n=0) · "
                f"Invalid opportunities {row.get('invalid', 0)}/{opportunity_denominator} "
                f"({row.get('invalid_rate', 0):.1f}%).",
                rich,
            ))
    return lines


def _edge_lines(store, *, rich=False):
    report = store.edge_report()
    overall = report["overall"]
    lines = [
        _wrap("<b>EDGE REVIEW · CONFIRMED TRADES ONLY</b>", rich),
        _wrap(f"Closed trade sample: {report['closed_confirmed_trades']}", rich),
    ]
    expectancy = overall.get("gross_expectancy_r")
    drawdown = overall.get("max_drawdown_r")
    lines.append(_wrap(
        f"Overall gross expectancy: {_number(expectancy, 3)}R · "
        f"Max drawdown: {_number(drawdown, 2)}R · "
        f"Win rate: {overall.get('win_rate', 0):.1f}%",
        rich,
    ))
    if not report["candidate_patterns"]:
        lines.append(_wrap(
            "No winning pattern sample yet. Log actual confirmed trades; no strategy changes are made automatically.",
            rich,
        ))
    else:
        lines.append(_wrap("<b>WINNING PATTERN OBSERVATIONS · LOSSES INCLUDED</b>", rich))
        for row in report["candidate_patterns"][:5]:
            factor = row.get("gross_profit_factor")
            factor_text = f"{factor:.2f}" if factor is not None else "n/a"
            label = "CANDIDATE" if row["candidate"] else "OBSERVE"
            lines.append(_wrap(
                f"<b>{_safe(row['method'])}</b> · {_safe(row['symbol'])} "
                f"{_safe(row['side'])} · {_safe(row['grade'])}\n"
                f"n={row['sample_size']} · W/L/BE {row['wins']}/{row['losses']}/{row['breakeven']} · "
                f"Win {row['win_rate']:.1f}% · E {_number(row['gross_expectancy_r'], 3)}R · "
                f"PF {factor_text} · DD {_number(row['max_drawdown_r'], 2)}R · "
                f"{label} · {row['evidence']}",
                rich,
            ))
        lines.append(_wrap(
            f"Candidate requires {report['candidate_min_samples']} R-calculated trades and positive gross expectancy.",
            rich,
        ))
    window = report["decay_window"]
    if report["decay_reviews"]:
        lines.append(_wrap("<b>RECENT EDGE REVIEW FLAGS</b>", rich))
        for row in report["decay_reviews"][:5]:
            lines.append(_wrap(
                f"{_safe(row['method'])} · {_safe(row['engine'])} · "
                f"{_safe(row['symbol'])} {_safe(row['side'])}: "
                f"last {row['recent_sample']} trades {_number(row['recent_gross_expectancy_r'], 3)}R; "
                f"prior {row['prior_sample']} {_number(row['prior_gross_expectancy_r'], 3)}R. "
                "Review manually; no strategy rules changed.",
                rich,
            ))
    else:
        lines.append(_wrap(
            f"Decay check: compare {window['recent']} recent trades with the prior "
            f"{window['prior']}; at least {window['minimum_total']} closed trades per method are needed.",
            rich,
        ))
    lines.append(_wrap("Metrics use gross P&L; fees are not recorded. They are review signals, not proof of a durable edge.", rich))
    return lines


def _performance_breakdown(stats, dimension, *, rich=False):
    rows = (stats or {}).get("by", {}).get(dimension, {})
    lines = [_wrap(f"<b>BY {dimension.upper()}</b>", rich)]
    if not rows:
        return lines + [_wrap("No resolved samples.", rich)]
    for label, item in sorted(rows.items()):
        trade_denominator = int(item.get("trade_outcomes", item.get("resolved_outcomes", 0)) or 0)
        opportunity_denominator = int(item.get("opportunities") or 0)
        if trade_denominator:
            lines.append(_wrap(
                f"<b>{_safe(label)}</b> · confirmed outcomes n={trade_denominator} · "
                f"W {item.get('wins', 0)} · L {item.get('losses', 0)} · "
                f"BE {item.get('breakeven', 0)} · Invalid opportunities "
                f"{item.get('invalid', 0)}/{opportunity_denominator}",
                rich,
            ))
        else:
            lines.append(_wrap(
                f"<b>{_safe(label)}</b> · no confirmed trade outcomes · "
                f"invalid opportunities {item.get('invalid', 0)}/{opportunity_denominator}",
                rich,
            ))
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
        trade_outcomes = int(stats.get("trade_outcomes", stats.get("resolved_outcomes", 0)) or 0)
        opportunities = int(stats.get("opportunities") or 0)
        body = [
            _wrap(f"Open trades: <b>{len(opens)}</b>", rich),
            _wrap(f"Active signals: <b>{len(active)}</b>", rich),
            _wrap(f"Confirmed closed trade outcomes: <b>{trade_outcomes}</b>", rich),
            _wrap(f"Resolved opportunities incl. invalid/expired: <b>{opportunities}</b>", rich),
            _wrap(f"Confirmed trades: <b>{stats.get('confirmed_trades', stats.get('trades', 0))}</b>", rich),
            _wrap("Choose a view below. Signal observations never imply an exchange fill.", rich),
            _wrap("Manual logging: /take &lt;signal_id&gt; &lt;fill&gt; &lt;quantity&gt; · /event &lt;trade_id&gt; &lt;event&gt; &lt;price&gt; [quantity] · /help", rich),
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
        body = [_performance_html(stats, rich=rich)] + _performance_breakdown(stats, "symbol", rich=rich) + _performance_breakdown(stats, "side", rich=rich) + _performance_breakdown(stats, "method", rich=rich)
        title = "PERFORMANCE"
    elif section == "engines":
        body = _engine_lines(stats, rich=rich)
        title = "ENGINE PERFORMANCE"
    elif section == "edge":
        body = _edge_lines(store, rich=rich)
        title = "EDGE REVIEW"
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
        trade_outcomes = int(stats.get("trade_outcomes", stats.get("resolved_outcomes", 0)) or 0)
        opportunities = int(stats.get("opportunities") or 0)
        body = [
            _wrap(f"Open trades: <b>{len(opens)}</b>", rich),
            _wrap(f"Active signals: <b>{len(active)}</b>", rich),
            _wrap(f"Confirmed closed trade outcomes: <b>{trade_outcomes}</b>", rich),
            _wrap(f"Resolved opportunities incl. invalid/expired: <b>{opportunities}</b>", rich),
            _wrap(f"Confirmed trades: <b>{stats.get('confirmed_trades', stats.get('trades', 0))}</b>", rich),
            _wrap("Choose a view below. Signal observations never imply an exchange fill.", rich),
            _wrap("Manual logging: /take &lt;signal_id&gt; &lt;fill&gt; &lt;quantity&gt; · /event &lt;trade_id&gt; &lt;event&gt; &lt;price&gt; [quantity] · /help", rich),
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
        body = [_performance_html(stats, rich=rich)] + _performance_breakdown(stats, "symbol", rich=rich) + _performance_breakdown(stats, "side", rich=rich) + _performance_breakdown(stats, "method", rich=rich)
    elif section == "engines":
        body = _engine_lines(stats, rich=rich)
    elif section == "edge":
        body = _edge_lines(store, rich=rich)
    else:
        recent = getattr(store, "recent_signal_events", None)
        events = recent(limit=15) if callable(recent) else []
        body = _signal_event_lines(events, rich=rich) or [_wrap("No signal lifecycle history recorded.", rich)]
    rich_html = _layout(title, "".join(body), rich=True)
    return plain, rich_html


def dashboard_text(section, store):
    return dashboard_content(section, store)[0]


def monthly_report_text(month, store):
    """Create a copyable monthly review from confirmed outcomes and lifecycle data."""
    report = store.edge_report(month=month)
    opportunities = store.monthly_opportunity_summary(month)
    overall = report["overall"]
    sample = int(report["closed_confirmed_trades"])
    win_rate = f"{overall['win_rate']:.1f}%" if sample else "n/a"
    expectancy = overall.get("gross_expectancy_r")
    profit_factor = overall.get("gross_profit_factor")
    drawdown = overall.get("max_drawdown_r")

    lines = [
        f"KINGS MONTHLY STRATEGY REVIEW · {month}",
        "",
        "CONFIRMED CLOSED TRADES (actual fills only)",
        f"Sample: {sample} · Wins: {overall['wins']} · Losses: {overall['losses']} · Breakeven: {overall['breakeven']}",
        f"Win rate: {win_rate} · Gross expectancy: {_number(expectancy, 3)}R",
        f"Gross profit factor: {_number(profit_factor, 2)} · Max drawdown: {_number(drawdown, 2)}R",
        f"Realized gross P&L: {_number(overall['gross_profit'] - overall['gross_loss'], 6)}",
        "",
        "INVALID / EXPIRED OPPORTUNITIES (separate; never counted as trades)",
        f"Invalidated: {opportunities['invalidated']['count']} · Expired: {opportunities['expired']['count']}",
        f"Observed entry touches: {opportunities['invalidated']['observed_entry_touches'] + opportunities['expired']['observed_entry_touches']} (price observation only; not proof of execution)",
    ]

    if sample < 20:
        lines.extend(["", "Evidence note: small sample; use for observation only, not strategy tuning."])
    else:
        lines.extend(["", "OUTCOME BREAKDOWN · confirmed trades only"])
        for dimension in ("engine", "symbol", "side"):
            rows = report["breakdowns"].get(dimension, [])
            if not rows:
                lines.append(f"{dimension.title()}: no confirmed outcomes")
                continue
            values = []
            for row in rows[:5]:
                value = row.get("gross_expectancy_r")
                values.append(
                    f"{row[dimension]} n={row['sample_size']} W/L/BE="
                    f"{row['wins']}/{row['losses']}/{row['breakeven']} "
                    f"WR={row['win_rate']:.1f}% Exp={_number(value, 2)}R"
                )
            lines.append(f"{dimension.title()}: " + "; ".join(values))

    candidates = report["candidate_patterns"]
    if candidates:
        lines.extend(["", "PATTERN CANDIDATES · wins surfaced, losses retained"])
        for row in candidates[:5]:
            label = "CANDIDATE" if row["candidate"] else "OBSERVATION ONLY"
            lines.append(
                f"{label}: {row['method']} · {row['engine']} · {row['symbol']} {row['side']} "
                f"n={row['sample_size']} W/L/BE={row['wins']}/{row['losses']}/{row['breakeven']} "
                f"Exp={_number(row['gross_expectancy_r'], 2)}R DD={_number(row['max_drawdown_r'], 2)}R"
            )
    else:
        lines.extend(["", "No confirmed pattern observations for this month."])

    if report["decay_reviews"]:
        lines.extend(["", "POSSIBLE EDGE DECAY · historical lookback through month end; review manually"])
        for row in report["decay_reviews"][:5]:
            lines.append(
                f"{row['method']} · {row['engine']} · {row['symbol']} {row['side']}: "
                f"prior {row['prior_sample']} trades {_number(row['prior_gross_expectancy_r'], 2)}R; "
                f"recent {row['recent_sample']} trades {_number(row['recent_gross_expectancy_r'], 2)}R"
            )

    lines.extend([
        "",
        "Gross metrics exclude fees (fee data unavailable). Invalid/expired opportunities are not execution outcomes.",
        "This report supports joint review; it does not change strategy rules automatically.",
    ])
    return "\n".join(lines)


COMMAND_HELP = (
    "KINGS manual trade logging (no order is placed):\n\n"
    "/take <signal_id> <actual_fill_price> <filled_quantity>\n"
    "Example format: /take SIGNAL_ID FILL_PRICE FILLED_QUANTITY\n\n"
    "/event <trade_id> <event_type> <actual_price> [quantity]\n"
    "Partial TP: /event TRADE_ID TP1_PARTIAL_CONFIRMED FILL_PRICE EXITED_QUANTITY\n"
    "Stop: /event TRADE_ID STRUCTURAL_SL_CONFIRMED FILL_PRICE\n"
    "Breakeven exit: /event TRADE_ID BREAKEVEN_STOP_CONFIRMED FILL_PRICE\n"
    "Full target: /event TRADE_ID TP1_CONFIRMED FILL_PRICE\n\n"
    "Use actual fills only. A market-price touch is not a confirmed trade.\n\n"
    "/monthly YYYY-MM — copyable strategy review for a calendar month.")


async def _trade_command_reply(message):
    await notify(message)
    return {"ok": True, "command_reply": True}


async def _handle_trade_command(command, parts, store, *, idempotency_key=None):
    if command == "/help":
        return await _trade_command_reply(COMMAND_HELP)

    if command == "/monthly":
        if len(parts) != 2 or re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", parts[1]) is None:
            return await _trade_command_reply(
                "Usage: /monthly YYYY-MM\nExample: /monthly 2026-12"
            )
        month = parts[1]
        try:
            report = monthly_report_text(month, store)
        except ValueError:
            return await _trade_command_reply("Month must use YYYY-MM format.")
        return await _trade_command_reply(report)

    if command == "/take":
        if len(parts) != 4:
            return await _trade_command_reply(
                "Usage: /take <signal_id> <actual_fill_price> <filled_quantity>\n"
                "Example format: /take SIGNAL_ID FILL_PRICE FILLED_QUANTITY\n"
                "Run this only after the entry actually fills.")
        try:
            signal_id = int(parts[1])
            entry_price = float(parts[2])
            quantity = float(parts[3])
            signal = store.get_signal(signal_id)
            if signal is None:
                return await _trade_command_reply(f"Signal {signal_id} was not found.")
            existing = next((row for row in store.trades(open_only=True)
                             if row.get("source_signal_id") == signal_id), None)
            if existing:
                return await _trade_command_reply(
                    f"Signal {signal_id} already has open trade #{existing['id']}. "
                    "Use /event to record its next confirmed fill.")
            payload = _parse_payload(signal)
            targets = payload.get("targets") or []
            trade_id = store.add_trade({
                "symbol": signal.get("symbol"),
                "side": signal.get("side"),
                "entry_price": entry_price,
                "quantity": quantity,
                "stop_price": payload.get("stop"),
                "targets": targets,
                "source_signal_id": signal_id,
                "notes": "User-confirmed fill recorded through Telegram /take.",
            }, idempotency_key=idempotency_key)
        except (TypeError, ValueError, KeyError) as exc:
            return await _trade_command_reply(f"Trade not recorded: {exc}")

        trade = next((row for row in store.trades() if row["id"] == trade_id), {})
        plain, rich = trade_event_message(
            trade,
            {"event_type": "USER_CONFIRMED_FILL", "price": entry_price, "quantity": quantity},
            activation=True,
        )
        await notify(
            plain,
            reply_markup=dashboard_keyboard(compact=True),
            rich_html=rich,
            parse_mode="HTML",
        )
        return {"ok": True, "trade_id": trade_id}

    if command == "/event":
        if len(parts) not in (4, 5):
            return await _trade_command_reply(
                "Usage: /event <trade_id> <event_type> <actual_price> [quantity]\n"
                "Example: /event 12 TP1_PARTIAL_CONFIRMED 90.10 0.20\n"
                "For a partial exit, include the quantity that actually filled.")
        try:
            trade_id = int(parts[1])
            event_type = parts[2].upper()
            price = float(parts[3])
            quantity = float(parts[4]) if len(parts) == 5 else None
            event_id = store.event(
                trade_id, event_type, price=price, quantity=quantity,
                notes="User-confirmed fill recorded through Telegram /event.",
                idempotency_key=idempotency_key,
            )
            trade = next((row for row in store.trades() if row["id"] == trade_id), {})
            event = next((row for row in store.trade_events(trade_id)
                          if row.get("id") == event_id), {})
        except (TypeError, ValueError, KeyError) as exc:
            return await _trade_command_reply(f"Trade update not recorded: {exc}")

        plain, rich = trade_event_message(trade, event)
        await notify(
            plain,
            reply_markup=dashboard_keyboard(compact=True),
            rich_html=rich,
            parse_mode="HTML",
        )
        return {"ok": True, "trade_id": trade_id, "event_id": event_id}

    return {"ok": True, "ignored": True}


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
    if command in {"/take", "/event", "/help", "/monthly"}:
        chat = message.get("chat") or {}
        sender = message.get("from") or {}
        chat_id = chat.get("id")
        if (
            chat.get("type") != "private"
            or chat_id is None
            or str(chat_id) != str(settings.telegram_chat_id)
            or str(sender.get("id")) != str(chat_id)
        ):
            return {"ok": False, "reason": "Manual trade commands require the authorized private chat."}
        update_id = update.get("update_id")
        command_key = f"telegram-update:{update_id}" if isinstance(update_id, int) else None
        return await _handle_trade_command(
            command,
            text.split(),
            store,
            idempotency_key=command_key,
        )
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
