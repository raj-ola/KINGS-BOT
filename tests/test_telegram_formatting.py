from types import SimpleNamespace

from kings.telegram_formatting import lifecycle_message, signal_message, trade_event_message


def candidate(side):
    targets = [88.5, 90.0, 92.5] if side == "LONG" else [83.5, 81.0, 78.5]
    stop = 84.0 if side == "LONG" else 88.0
    return SimpleNamespace(
        symbol="AAVEUSDT", side=side, method="4H_BREAKDOWN_RETEST",
        entry_low=86.0, entry_high=87.0, setup_level=86.5,
        stop=stop, targets=targets, rr_to_tp1=2.0,
        grade="RULE-QUALIFIED", status="ACTIONABLE_SIGNAL",
        rationale="Completed 4H pivot breakdown and retest.",
        engine="4H",
    )


def test_long_signal_has_structured_sections_and_database_footer():
    fallback, rich = signal_message(
        candidate("LONG"),
        stats={
            "wins": 1, "losses": 0, "breakeven": 1, "invalidated": 1,
                "expired": 0, "invalid": 1, "loss_count": 0,
            "resolved_outcomes": 2, "trade_outcomes": 2,
                "opportunities": 3,
            "win_rate": 50.0, "loss_rate": 0.0, "breakeven_rate": 50.0,
            "invalid_rate": 33.3, "confirmed_trades": 2,
            "open_positions": 1, "closed_positions": 1,
            "partial_exits": 1, "realized_gross_pnl": 0.5,
        },
        signal_id=7, revision=2, generation=1,
    )
    assert "🟢 <b>LONG | AAVEUSDT</b>" in fallback
    assert "TRADE PLAN" in fallback and "SETUP CONTEXT" in fallback
    assert "Gross R:R to TP1" in fallback and "Gross R:R to TP3" in fallback
    assert "Signal #7" in fallback and "Rev 2" in fallback
    assert "Breakeven rate: <b>1/2 · 50.0%</b>" in fallback
    assert "Loss rate" in fallback and "Invalid opportunities" in fallback
    assert "Manual execution only. No exchange order was placed." in fallback
    assert "<hr/>" in rich
    assert "<tg-button-row>" in rich


def test_consensus_line_explains_provider_availability_and_neutrality():
    item = candidate("SHORT")
    item.cross_provider_consensus = {
        "status": "NO_DIRECTIONAL_CONSENSUS",
        "strength": "NONE",
        "independent_domains_available": 0,
        "domain_statuses": {
            "funding": "FUNDING_NEUTRAL",
            "liquidation": "DISABLED",
        },
    }
    fallback, _ = signal_message(item)
    assert "0/2 domains" in fallback
    assert "BingX funding FUNDING_NEUTRAL" in fallback
    assert "Blockmetric liquidation DISABLED" in fallback


def test_signal_outside_entry_zone_is_labeled_wait_not_actionable():
    item = candidate("LONG")
    item.entry_low = 2.21
    item.entry_high = 2.24
    item.reference_price = 2.31
    item.trend_alignment = "COUNTERTREND"
    fallback, _ = signal_message(item, stats={})
    assert "WAIT FOR ENTRY ZONE" in fallback
    assert "wait for price to reach this zone; do not chase" in fallback
    assert "EMA trend alignment: COUNTERTREND" in fallback
    assert "ACTIONABLE SIGNAL" not in fallback


def test_signal_inside_entry_zone_requires_manual_fill_confirmation():
    item = candidate("LONG")
    item.entry_low = 2.21
    item.entry_high = 2.24
    item.reference_price = 2.23
    fallback, _ = signal_message(item, stats={})
    assert "PRICE IN ENTRY ZONE" in fallback
    assert "confirm any actual fill manually" in fallback


def test_short_update_uses_red_indicator_and_escapes_untrusted_text():
    item = candidate("SHORT")
    item.rationale = "Pivot <rejected> & failed"
    fallback, rich = signal_message(item, event_label="SIGNAL UPDATE", stats={}, revision=3)
    assert "🔴 <b>SHORT | AAVEUSDT</b>" in fallback
    assert "SIGNAL UPDATE" in fallback
    assert "&lt;rejected&gt; &amp; failed" in fallback
    assert "Win/loss rates unavailable (0 confirmed closed trade outcomes)." in fallback
    assert "Win rate:" not in fallback
    assert "&lt;rejected&gt; &amp; failed" in rich


def test_lifecycle_notifications_are_compact_and_mark_observations():
    text, rich = lifecycle_message({
        "event_type": "OBSERVED_TP1_PRICE_TOUCH", "symbol": "NEARUSDT",
        "side": "LONG", "trade_id": 41, "lifecycle_status": "REVIEW ONLY",
        "price": 13.0,
    })
    assert "TP1 LEVEL REACHED · OBSERVED" in text
    assert "Trade ID 41" in text
    assert "not confirmed" in text
    assert "<tg-button-row>" in rich


def test_invalidated_and_expired_opportunities_are_not_trade_losses():
    invalid, _ = lifecycle_message({
        "event_type": "INVALIDATED", "symbol": "NEARUSDT", "side": "LONG",
        "signal_id": 3, "lifecycle_status": "INVALIDATED", "price": 9.0,
    })
    expired, _ = lifecycle_message({
        "event_type": "EXPIRED", "symbol": "AAVEUSDT", "side": "SHORT",
        "signal_id": 4, "lifecycle_status": "EXPIRED",
    })
    assert "OPPORTUNITY INVALIDATED" in invalid
    assert "Signal ID 3" in invalid
    assert "not a confirmed trade fill" in invalid
    assert "OPPORTUNITY EXPIRED" in expired
    assert "Signal ID 4" in expired


def test_confirmed_trade_message_identifies_manual_confirmation():
    text, _ = trade_event_message(
        {"id": 12, "symbol": "AAVEUSDT", "side": "SHORT", "status": "OPEN"},
        {"event_type": "TP1_PARTIAL_CONFIRMED", "price": 90, "quantity": 0.5},
    )
    assert "CONFIRMED TRADE UPDATE" in text
    assert "Trade ID 12" in text
    assert "Confirmed quantity: <b>0.5</b>" in text
    assert "user" in text.lower()
