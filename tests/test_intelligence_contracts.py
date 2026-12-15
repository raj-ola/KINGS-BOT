from datetime import datetime, timezone
import pytest

from kings.integrations.contracts import LiquidationIntelligence


def payload(**overrides):
    data = {
        "schema_version": "1.0",
        "provider": "HAMMER",
        "symbol": "NEARUSDT",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "bias": "BALANCED",
        "long_liquidation_usd": 1200.0,
        "short_liquidation_usd": 900.0,
        "zones": [],
    }
    data.update(overrides)
    return data


def test_hammer_contract_accepts_fresh_allowlisted_payload():
    result = LiquidationIntelligence.from_payload(payload())
    assert result.symbol == "NEARUSDT"
    assert result.provider == "HAMMER"
    assert result.long_liquidation_usd == 1200.0


def test_hammer_contract_rejects_non_kings_symbol():
    with pytest.raises(ValueError, match="allowlist"):
        LiquidationIntelligence.from_payload(payload(symbol="BTCUSDT"))


def test_hammer_contract_rejects_stale_payload():
    with pytest.raises(ValueError, match="stale"):
        LiquidationIntelligence.from_payload(payload(generated_at="2020-01-01T00:00:00+00:00"))


def test_hammer_contract_rejects_unknown_schema():
    with pytest.raises(ValueError, match="schema"):
        LiquidationIntelligence.from_payload(payload(schema_version="2.0"))
