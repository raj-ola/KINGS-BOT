"""Telegram message formatting with rich-message and legacy HTML variants."""

from html import escape
import math


def _get(source, name, default=None):
    if isinstance(source, dict):
        return source.get(name, default)
    return getattr(source, name, default)


def _number(value, digits=8):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "unavailable"
    if not math.isfinite(number):
        return "unavailable"
    return f"{number:.{digits}f}".rstrip("0").rstrip(".") or "0"


def _safe(value):
    return escape(str(value if value is not None else "unavailable"), quote=False)


def _section(title, rich):
    return f"<h3>{_safe(title)}</h3>" if rich else f"<b>{_safe(title)}</b>"


def _divider(rich):
    return "<hr/>" if rich else "━━━━━━━━━━━━━━━━"


def dashboard_keyboard(*, legacy=False, compact=False):
    rows = [
        [
            {"text": "MAIN DASHBOARD", "callback_data": "dash:main", "style": "primary"},
            {"text": "OPEN TRADES", "callback_data": "dash:open", "style": "success"},
        ],
        [
            {"text": "ACTIVE SIGNALS", "callback_data": "dash:active", "style": "primary"},
            {"text": "TRADE HISTORY", "callback_data": "dash:history"},
        ],
        [
            {"text": "PERFORMANCE", "callback_data": "dash:performance", "style": "success"},
            {"text": "ENGINE PERFORMANCE", "callback_data": "dash:engines"},
        ],
        [
            {"text": "EDGE REVIEW", "callback_data": "dash:edge", "style": "primary"},
            {"text": "SIGNAL HISTORY", "callback_data": "dash:signals"},
        ],
    ]
    if compact:
        rows = [
            [
                {"text": "DASHBOARD", "callback_data": "dash:main", "style": "primary"},
                {"text": "OPEN TRADES", "callback_data": "dash:open", "style": "success"},
                {"text": "PERFORMANCE", "callback_data": "dash:performance", "style": "success"},
            ],
        ]
    if legacy:
        rows = [[{key: value for key, value in button.items() if key != "style"} for button in row] for row in rows]
    return {"inline_keyboard": rows}


def dashboard_rich_buttons(*, compact=False):
    buttons = [
        ("MAIN DASHBOARD", "main", "primary"),
        ("OPEN TRADES", "open", "success"),
        ("ACTIVE SIGNALS", "active", "primary"),
        ("TRADE HISTORY", "history", "primary"),
        ("PERFORMANCE", "performance", "success"),
        ("ENGINE PERFORMANCE", "engines", "primary"),
        ("EDGE REVIEW", "edge", "primary"),
        ("SIGNAL HISTORY", "signals", "primary"),
    ]
    if compact:
        buttons = [
            ("DASHBOARD", "main", "primary"),
            ("OPEN TRADES", "open", "success"),
            ("PERFORMANCE", "performance", "success"),
        ]
    rows = []
    for start in range(0, len(buttons), 2):
        row = buttons[start:start + 2]
        rows.append(
            "<tg-button-row>"
            + "".join(
                f'<tg-button type="callback_data" style="{style}" data="dash:{key}">{_safe(label)}</tg-button>'
                for label, key, style in row
            )
            + "</tg-button-row>"
        )
    return "".join(rows)


def _performance_html(stats, *, rich):
    stats = stats or {}
    denominator = int(stats.get("trade_outcomes", stats.get("resolved_outcomes", 0)) or 0)
    opportunity_denominator = int(stats.get("opportunities") or 0)
    wins = int(stats.get("wins") or 0)
    sl_losses = int(stats.get("losses") or 0)
    breakeven = int(stats.get("breakeven") or 0)
    invalid = int(stats.get("invalid") or 0)
    invalidated = int(stats.get("invalidated") or 0)
    expired = int(stats.get("expired") or 0)
    loss_count = int(stats.get("loss_count", sl_losses))
    rows = [_section("KINGS PERFORMANCE | CONFIRMED TRADES AND OPPORTUNITIES", rich)]
    if denominator:
        rows.extend([
            f"Win rate: <b>{wins}/{denominator} · {float(stats.get('win_rate') or 0):.1f}%</b>",
            f"Loss rate: <b>{loss_count}/{denominator} · {float(stats.get('loss_rate') or 0):.1f}%</b> (SL {sl_losses})",
            f"Breakeven rate: <b>{breakeven}/{denominator} · {float(stats.get('breakeven_rate') or 0):.1f}%</b>",
        ])
    else:
        rows.append("Win/loss rates unavailable (0 confirmed closed trade outcomes).")
    if opportunity_denominator:
        rows.append(
            f"Invalid opportunities: <b>{invalid}/{opportunity_denominator} · "
            f"{float(stats.get('invalid_rate') or 0):.1f}%</b> "
            f"(invalidated {invalidated}; expired {expired}; not trade fills)"
        )
    else:
        rows.append("No invalidated or expired opportunities recorded.")
    rows.extend([
        _divider(rich),
        _section("CONFIRMED TRADE ACCOUNTING", rich),
        f"Confirmed trades: {int(stats.get('confirmed_trades', stats.get('trades', 0)) or 0)} · Open: {int(stats.get('open_positions') or 0)} · Closed: {int(stats.get('closed_positions') or 0)}",
        f"Confirmed partial exits: {int(stats.get('partial_exits') or 0)}",
        f"Realized gross P&amp;L: <b>{_number(stats.get('realized_gross_pnl', stats.get('realized_pnl', 0)), 6)}</b>",
        "Net P&amp;L: unavailable (fees and costs are not recorded).",
    ])
    if rich:
        return "".join(f"<p>{row}</p>" if not row.startswith(("<h3>", "<hr/>")) else row for row in rows)
    return "\n".join(rows)


def signal_message(candidate, *, liquidity=None, stats=None, event_label="NEW SIGNAL", revision=None, generation=None, signal_id=None):
    symbol = _get(candidate, "symbol", "UNKNOWN")
    side = str(_get(candidate, "side", "UNKNOWN")).upper()
    marker = "🟢" if side == "LONG" else "🔴" if side == "SHORT" else "⚪"
    method = _get(candidate, "method", "UNKNOWN")
    timeframe = _get(candidate, "timeframe") or ("4H" if str(method).startswith("4H") else "1D SWING" if str(method).startswith("SWING") else "UNKNOWN TIMEFRAME")
    grade = _get(candidate, "grade", "UNRATED")
    status = str(_get(candidate, "status", "ACTIONABLE_SIGNAL")).replace("_", " ")
    entry_low = _get(candidate, "entry_low")
    entry_high = _get(candidate, "entry_high")
    reference_price = _get(candidate, "reference_price")
    entry_state_line = None
    try:
        reference_value = float(reference_price)
        low_value = float(entry_low)
        high_value = float(entry_high)
        if not all(math.isfinite(value) for value in (reference_value, low_value, high_value)):
            raise ValueError
        if low_value <= reference_value <= high_value:
            status = "PRICE IN ENTRY ZONE"
            entry_state_line = "Entry state: price is in zone; confirm any actual fill manually."
        elif (side == "LONG" and reference_value > high_value) or (side == "SHORT" and reference_value < low_value):
            status = "WAIT FOR ENTRY ZONE"
            entry_state_line = "Entry state: wait for price to reach this zone; do not chase."
        else:
            status = "PRICE THROUGH ENTRY ZONE"
            entry_state_line = "Entry state: price moved through the zone; wait for a fresh reassessment."
    except (TypeError, ValueError):
        pass
    status_marker = "🟢" if "ACTIONABLE" in status.upper() else "🟠" if any(x in status.upper() for x in ("APPROACH", "ENTRY ZONE", "THROUGH ENTRY")) else "⚪"
    entry_mid = None
    try:
        entry_mid = (float(entry_low) + float(entry_high)) / 2
    except (TypeError, ValueError):
        pass
    stop = _get(candidate, "stop")
    targets = list(_get(candidate, "targets", []) or [])[:3]
    anchor = _get(candidate, "setup_level", "unavailable")
    revision_text = f" · Rev {revision}" if revision is not None else ""
    generation_text = f" · Gen {generation}" if generation is not None else ""
    signal_text = f" · Signal #{signal_id}" if signal_id is not None else ""
    reason = str(_get(candidate, "rationale", "Structural context unavailable."))
    if len(reason) > 320:
        reason = reason[:317].rsplit(" ", 1)[0] + "…"
    consensus = _get(candidate, "cross_provider_consensus", {})
    if not isinstance(consensus, dict):
        consensus = {}
    consensus_line = "Provider consensus: unavailable"
    if consensus:
        domains = consensus.get("domain_statuses") or {}
        evidence = []
        if domains.get("funding"):
            evidence.append(f"BingX funding {domains['funding']}")
        if domains.get("liquidation"):
            evidence.append(f"Blockmetric liquidation {domains['liquidation']}")
        evidence_text = f" ({'; '.join(evidence)})" if evidence else ""
        consensus_line = (
            "Provider consensus: "
            f"{consensus.get('status', 'UNAVAILABLE')} · "
            f"{consensus.get('strength', 'NONE')}"
            f" · {consensus.get('independent_domains_available', 0)}/2 domains"
            f"{evidence_text}"
        )
    liquidity = liquidity if isinstance(liquidity, dict) else {}
    liquidity_parts = [f"Liquidity: {liquidity.get('status', 'UNAVAILABLE')}"]
    if liquidity.get("imbalance") is not None:
        liquidity_parts.append(f"Imbalance: {_number(liquidity['imbalance'], 4)}")
    if liquidity.get("spread_bps") is not None:
        liquidity_parts.append(f"Spread: {_number(liquidity['spread_bps'], 2)} bps")

    rr_rows = []
    if entry_mid is not None:
        try:
            risk = abs(entry_mid - float(stop))
            if math.isfinite(risk) and risk > 0:
                for index, target in enumerate(targets, 1):
                    reward = float(target) - entry_mid if side == "LONG" else entry_mid - float(target)
                    ratio = reward / risk
                    if math.isfinite(ratio) and ratio > 0:
                        rr_rows.append((index, ratio))
        except (TypeError, ValueError):
            rr_rows = []

    def render(rich):
        title = f"<h3>KINGS · {_safe(event_label)}</h3>" if rich else f"<b>KINGS · {_safe(event_label)}</b>"
        headline = f"{marker} <b>{_safe(side)} | {_safe(symbol)}</b>"
        top = [title, headline,
               f"{_safe(timeframe)} · {_safe(method)} · {_safe(grade)}",
               f"{status_marker} {_safe(status)}{_safe(signal_text)}{_safe(revision_text)}{_safe(generation_text)}",
               _divider(rich), _section("TRADE PLAN", rich),
               f"Entry zone: <b>{_number(entry_low)} – {_number(entry_high)}</b>",
               f"POI anchor: <b>{_number(anchor)}</b>",
               f"🛑 Structural stop: <b>{_number(stop)}</b>",
               _section("TARGETS", rich)]
        for index, target in enumerate(targets, 1):
            top.append(f"🟢 TP{index}: <b>{_number(target)}</b>")
        for index, ratio in rr_rows:
            top.append(f"Gross R:R to TP{index}: <b>{ratio:.2f}R</b>")
        top.extend([
            _divider(rich), _section("SETUP CONTEXT", rich),
            _safe(reason), _safe(" · ".join(liquidity_parts)), _safe(consensus_line),
            "<i>Manual execution only. No exchange order was placed.</i>",
            _divider(rich), _performance_html(stats, rich=rich),
        ])
        if entry_state_line:
            top.insert(7, _safe(entry_state_line))
        trend_alignment = _get(candidate, "trend_alignment")
        if trend_alignment:
            top.insert(top.index(_safe(reason)) + 1, _safe(f"EMA trend alignment: {trend_alignment}"))
        if rich:
            return "".join(f"<p>{line}</p>" if not line.startswith(("<h3>", "<h1>", "<hr/>", "<p>", "<b>KINGS", "<b>TRADE", "<b>TARGETS", "<b>SETUP", "<b>KINGS PERFORMANCE", "<b>CONFIRMED", "<i>")) else line for line in top)
        return "\n\n".join(top)

    fallback = render(False)
    rich_html = render(True) + dashboard_rich_buttons(compact=True)
    return fallback, rich_html


def lifecycle_message(event):
    event_type = str(event.get("event_type", "UPDATE"))
    symbol = _safe(event.get("symbol", "UNKNOWN"))
    side = _safe(event.get("side", "UNKNOWN"))
    is_trade = event.get("trade_id") is not None
    record_id = event.get("trade_id") if is_trade else event.get("signal_id", "—")
    id_label = "Trade ID" if is_trade else "Signal ID"
    price = event.get("price")
    labels = {
        "ENTRY_APPROACHING": ("🟠 ENTRY APPROACHING", "Observed price is near the entry zone."),
        "ENTRY_ZONE_TOUCH": ("⚪ ENTRY ZONE TOUCHED · OBSERVED", "Entry-zone price touch observed; no fill is inferred."),
        "SIGNAL_STRUCTURAL_INVALIDATION_PRICE_TOUCH": ("🟠 INVALIDATION LEVEL CROSSED · REVIEW", "Observed level crossing only; lifecycle review follows."),
        "OBSERVED_STOP_PRICE_TOUCH": ("🟠 STOP LEVEL CROSSED · REVIEW", "Observed stop-price touch only; not a confirmed exit."),
        "INVALIDATED": ("⚪ OPPORTUNITY INVALIDATED", "Signal lifecycle ended; this was not a confirmed trade fill."),
        "EXPIRED": ("⚪ OPPORTUNITY EXPIRED", "Signal lifecycle ended before confirmed activation."),
    }
    if event_type.startswith("OBSERVED_TP") and event_type.endswith("_PRICE_TOUCH"):
        target = event_type.removeprefix("OBSERVED_").removesuffix("_PRICE_TOUCH")
        title, detail = (f"🟢 {target} LEVEL REACHED · OBSERVED", "Observed price touch only; target execution is not confirmed.")
    else:
        title, detail = labels.get(event_type, (f"⚪ {_safe(event_type.replace('_', ' '))}", "Lifecycle update; execution is not inferred."))
    rev = f" · Rev {event.get('revision')}" if event.get("revision") is not None else ""
    generation = f" · Gen {event.get('generation')}" if event.get("generation") is not None else ""
    price_line = f"Observed price: <b>{_number(price)}</b>" if price is not None else ""
    manual_order_note = (
        "If you placed a pending limit for this opportunity, cancel it manually; "
        "KINGS cannot view or change exchange orders."
        if event_type in {"INVALIDATED", "EXPIRED"}
        else ""
    )
    plain = (
        f"<b>KINGS · SIGNAL LIFECYCLE</b>\n\n"
        f"{title}\n<b>{symbol} | {side}</b> · {id_label} {record_id}{_safe(rev)}{_safe(generation)}\n"
        f"Status: <b>{_safe(event.get('lifecycle_status', event_type.replace('_', ' ')))}</b>\n"
        f"{price_line}\n{_safe(event.get('notes') or detail)}\n"
        f"{_safe(manual_order_note) if manual_order_note else ''}\n\n"
        "<i>Price observation only unless explicitly marked confirmed.</i>"
    )
    rich = (
        "<h3>KINGS · SIGNAL LIFECYCLE</h3>"
        f"<h2>{title}</h2><p><b>{symbol} | {side}</b> · {id_label} {record_id}{_safe(rev)}{_safe(generation)}</p>"
        f"<p>Status: <b>{_safe(event.get('lifecycle_status', event_type.replace('_', ' ')))}</b></p>"
        +(f"<p>{price_line}</p>" if price_line else "")
        +f"<p>{_safe(event.get('notes') or detail)}</p>"
        +(f"<p>{_safe(manual_order_note)}</p>" if manual_order_note else "")
        +"<footer>Price observation only unless explicitly marked confirmed.</footer>"
        +dashboard_rich_buttons(compact=True)
    )
    return plain, rich


def hourly_opportunity_review_message(review_at, scan_status, opportunities, *, part=None):
    """Format the hourly market check without implying fills or exchange access."""
    part_text = f" · Part {part[0]}/{part[1]}" if part and part[1] > 1 else ""
    lines = [
        "<b>KINGS · HOURLY OPPORTUNITY REVIEW</b>",
        f"As of {_safe(review_at)} · Scan: <b>{_safe(scan_status)}</b>{_safe(part_text)}",
    ]
    rich_rows = [
        "<h3>KINGS · HOURLY OPPORTUNITY REVIEW</h3>",
        f"<p>As of {_safe(review_at)} · Scan: <b>{_safe(scan_status)}</b>{_safe(part_text)}</p>",
    ]
    if not opportunities and scan_status != "OK":
        lines.extend([
            "Fresh market data was unavailable; current signal validity and entry timing could not be checked.",
            "Do not place or rely on a pending order using stale prices. Check KINGS health and review orders manually.",
        ])
        rich_rows.extend([
            "<p>Fresh market data was unavailable; current signal validity and entry timing could not be checked.</p>",
            "<p>Do not place or rely on a pending order using stale prices. Check KINGS health and review orders manually.</p>",
        ])
    elif not opportunities:
        lines.extend([
            "No active signal opportunities for the scanned symbols.",
            "Check any manually placed limits linked to expired or invalidated signals.",
        ])
        rich_rows.extend([
            "<p>No active signal opportunities for the scanned symbols.</p>",
            "<p>Check any manually placed limits linked to expired or invalidated signals.</p>",
        ])
    else:
        if scan_status != "OK":
            partial_notice = "At least one symbol could not be refreshed; this review is incomplete."
            lines.append(_safe(partial_notice))
            rich_rows.append(f"<p>{_safe(partial_notice)}</p>")
        for opportunity in opportunities:
            symbol = _safe(opportunity.get("symbol", "UNKNOWN"))
            side = _safe(opportunity.get("side", "UNKNOWN"))
            signal_id = _safe(opportunity.get("id", "—"))
            revision = _safe(opportunity.get("revision", 1))
            generation = _safe(opportunity.get("generation", 1))
            status = str(opportunity.get("lifecycle_status", "ACTIVE")).upper()
            price = opportunity.get("price")
            low = opportunity.get("entry_low")
            high = opportunity.get("entry_high")
            stop = opportunity.get("stop")
            tp1 = opportunity.get("tp1")
            state = opportunity.get("entry_state", "Entry state unavailable; review manually.")
            price_state = opportunity.get("price_state", "")
            title = (
                f"<b>{symbol} {side}</b> · Signal #{signal_id} · "
                f"Rev {revision} · Gen {generation} · {_safe(status)}"
            )
            detail = (
                f"Current price {_number(price)} · entry {_number(low)}–{_number(high)}"
                + (f" · {_safe(price_state)}" if price_state else "")
            )
            risk = f"Structural stop {_number(stop)} · TP1 {_number(tp1)}"
            if status == "WATCHING":
                instruction = (
                    "Setup is not currently requalified by the latest strategy scan. "
                    "Review any pending limit and consider cancelling until requalified."
                )
            else:
                instruction = state
            lines.extend(["", title, detail, risk, _safe(instruction)])
            rich_rows.append(
                f"<hr/><p>{title}</p><p>{detail}</p><p>{risk}</p><p>{_safe(instruction)}</p>"
            )
    note = (
        "Market prices are observations, not fills. KINGS cannot see exchange orders; "
        "confirm fills and cancel orders manually when the setup is invalid or expired."
    )
    lines.extend(["", f"<i>{_safe(note)}</i>"])
    rich_rows.append(f"<footer>{_safe(note)}</footer>")
    return "\n".join(lines), "".join(rich_rows) + dashboard_rich_buttons(compact=True)


def trade_event_message(trade, event, *, activation=False):
    symbol = _safe(trade.get("symbol", "UNKNOWN"))
    side = _safe(trade.get("side", "UNKNOWN"))
    trade_id = trade.get("id", "—")
    event_type = event.get("event_type", "USER_CONFIRMED_FILL")
    price = event.get("price")
    quantity = event.get("quantity")
    if activation:
        title = "🟢 USER-CONFIRMED ACTIVATION"
        body = "User-confirmed trade activation. KINGS did not place an exchange order."
    else:
        title = "✅ CONFIRMED TRADE UPDATE"
        body = str(event_type).replace("_", " ").title()
    lines = [
        "<b>KINGS · TRADE LIFECYCLE</b>",
        f"{title}",
        f"<b>{symbol} | {side}</b> · Trade ID {trade_id}",
        f"Status: <b>{_safe(trade.get('status', 'OPEN'))}</b>",
        f"Event: {_safe(body)}",
    ]
    if price is not None:
        if event_type in {"STOP_REVISED", "BREAKEVEN_PROTECTION_SET"}:
            lines.append(f"Updated stop: <b>{_number(price)}</b>")
        else:
            lines.append(f"Confirmed price: <b>{_number(price)}</b>")
    if quantity is not None:
        lines.append(f"Confirmed quantity: <b>{_number(quantity)}</b>")
    if trade.get("outcome"):
        lines.append(f"Final outcome: <b>{_safe(trade['outcome'])}</b>")
    if event.get("notes"):
        lines.append(f"Notes: {_safe(event['notes'])}")
    lines.extend(["<i>Manual execution only. Confirmation was supplied by the user.</i>"])
    plain = "\n\n".join(lines)
    rich = "<h3>KINGS · TRADE LIFECYCLE</h3><h2>" + title + "</h2>" + "".join(f"<p>{line}</p>" for line in lines[2:]) + dashboard_rich_buttons(compact=True)
    return plain, rich
