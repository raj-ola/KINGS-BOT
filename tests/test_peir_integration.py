import asyncio
import hashlib
import hmac
import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from kings.manager import KingsManager, fmt_candidate
from kings.peir_client import (
    PeirClient,
    PeirClientConfigError,
    PeirClientPayloadError,
    PeirClientTransportError,
)


SECRET = "kings-peir-integration-secret-012345678901234567890"


def signal_payload():
    return {
        "contract_version": "peir.signal.v1",
        "source_bot": "KINGS",
        "signal_id": "kings:1:g1:r1",
        "event_id": "kings:event:1:g1:r1",
        "symbol": "NEARUSDT",
        "side": "LONG",
        "status": "ACTIONABLE_SIGNAL",
        "entry_price": 100,
        "stop_price": 95,
        "targets": [105, 110],
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "strategy_version": "kings:BREAKOUT_RETEST",
        "metadata": {"entry_mapping": "zone_midpoint"},
    }


def lifecycle_payload():
    return {
        "contract_version": "peir.signal_lifecycle.v1",
        "source_bot": "KINGS",
        "snapshot_id": "kings:lifecycle:1",
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "signals": [],
    }


def edge_payload():
    return {
        "snapshot_id": "kings:edge:1",
        "edge_id": "kings-edge",
        "edge_version": "kings-edge.v1",
        "measured_at": datetime.now(timezone.utc).isoformat(),
        "sample_count": 4,
        "closed_trades": 2,
        "realized_pnl": "1.25",
        "unrealized_pnl": None,
        "win_rate": "0.5",
        "max_drawdown": None,
        "profit_factor": None,
        "status": "NOT_VERIFIED",
        "deployment_status": "PAPER",
        "source": "BOT_ATTESTED",
    }


class FakeTransport:
    def __init__(self, responses=None, errors=None):
        self.responses = list(responses or [])
        self.errors = list(errors or [])
        self.calls = []

    def __call__(self, method, url, body, headers, timeout):
        self.calls.append((method, url, body, dict(headers), timeout))
        if self.errors:
            raise self.errors.pop(0)
        return self.responses.pop(0) if self.responses else SimpleNamespace(
            status=202, body=b'{"accepted":true}'
        )


def make_client(transport, **kwargs):
    return PeirClient(
        "http://127.0.0.1:8185", SECRET, transport=transport,
        backoff_seconds=0, jitter_seconds=0, **kwargs,
    )


def test_signal_hmac_binds_body_target_and_stable_idempotency_key():
    transport = FakeTransport()
    result = make_client(transport).send_signal(signal_payload())

    assert result.status == 202
    method, url, body, headers, _ = transport.calls[0]
    assert (method, url) == ("POST", "http://127.0.0.1:8185/v1/signals")
    assert len(headers["Idempotency-Key"]) == 64
    digest = hashlib.sha256(body).hexdigest()
    canonical = "\n".join((
        "peir.hmac.v2", "POST", "/v1/signals", "KINGS",
        headers["X-PEIR-Timestamp"], headers["X-PEIR-Nonce"], digest,
    )).encode()
    assert headers["X-PEIR-Signature"] == hmac.new(
        SECRET.encode(), canonical, hashlib.sha256
    ).hexdigest()


def test_probe_checks_peir_health_origin_before_handoff():
    transport = FakeTransport(responses=[SimpleNamespace(
        status=200, body=b'{"status":"ok"}'
    )])

    result = make_client(transport).probe()

    assert result.status == 200
    assert transport.calls[0][0:2] == (
        "GET", "http://127.0.0.1:8185/health"
    )


def test_enabled_candidate_label_describes_authenticated_peir_execution(monkeypatch):
    monkeypatch.setattr("kings.manager.settings.peir_enabled", True)
    candidate = SimpleNamespace(
        symbol="NEARUSDT", side="LONG", method="BREAKOUT_RETEST",
        grade="A", entry_low=99.0, entry_high=101.0, setup_level=100.0,
        stop=95.0, targets=[105.0, 110.0], rr_to_tp1=1.8,
        rationale="validated setup", status="ACTIONABLE_SIGNAL",
    )

    message = fmt_candidate(candidate)

    assert "Execution delegated to authenticated PEIR" in message
    assert "Manual execution only" not in message


def test_lifecycle_uses_stable_snapshot_idempotency_key():
    transport = FakeTransport()
    result = make_client(transport).send_lifecycle(lifecycle_payload())

    assert result.status == 202
    method, url, _, headers, _ = transport.calls[0]
    assert (method, url) == ("POST", "http://127.0.0.1:8185/v1/lifecycle")
    expected = hashlib.sha256(
        b"KINGS:lifecycle:kings:lifecycle:1"
    ).hexdigest()
    assert headers["Idempotency-Key"] == expected


def test_edge_snapshot_uses_authenticated_paper_contract_and_idempotency():
    transport = FakeTransport()
    result = make_client(transport).send_edge_performance(edge_payload())

    assert result.status == 202
    method, url, _, headers, _ = transport.calls[0]
    assert (method, url) == ("POST", "http://127.0.0.1:8185/v1/edge-performance")
    assert headers["Idempotency-Key"] == hashlib.sha256(
        b"KINGS:edge:kings:edge:1"
    ).hexdigest()


def test_edge_snapshot_rejects_non_attested_deployment_before_transport():
    transport = FakeTransport()
    payload = edge_payload()
    payload["deployment_status"] = "LIVE"
    with pytest.raises(PeirClientPayloadError):
        make_client(transport).send_edge_performance(payload)
    assert transport.calls == []


def test_retry_budget_is_bounded_and_nonce_changes():
    transport = FakeTransport(errors=[PeirClientTransportError("timeout")] * 4)
    with pytest.raises(PeirClientTransportError):
        make_client(transport, max_retries=2).send_signal(signal_payload())
    assert len(transport.calls) == 3


def test_live_fields_and_wrong_source_are_rejected_before_transport():
    transport = FakeTransport()
    payload = signal_payload()
    payload["live_order"] = "BUY"
    with pytest.raises(PeirClientPayloadError):
        make_client(transport).send_signal(payload)
    assert transport.calls == []

    payload = signal_payload()
    payload["source_bot"] = "JACKAL"
    with pytest.raises(PeirClientPayloadError):
        make_client(transport).send_signal(payload)
    assert transport.calls == []


def test_secret_file_and_origin_validation(tmp_path):
    secret_file = tmp_path / "kings_peir_hmac"
    secret_file.write_text(SECRET, encoding="utf-8")
    client = PeirClient.from_secret_file(
        "http://127.0.0.1:8185", str(secret_file)
    )
    assert client.base_url == "http://127.0.0.1:8185"
    with pytest.raises(PeirClientConfigError):
        PeirClient("http://127.0.0.1:8185/path", SECRET)


def test_kings_signal_mapping_preserves_zone_metadata():
    candidate = SimpleNamespace(
        symbol="NEARUSDT", side="LONG", method="BREAKOUT_RETEST",
        grade="A", entry_low=99.0, entry_high=101.0, stop=95.0,
        targets=[105.0, 110.0], structural_invalidation=94.0,
        rationale="validated setup", status="ACTIONABLE_SIGNAL",
        source_candle_close=123, engine="TREND_FOLLOWING", manager_score=8.5,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    payload = KingsManager._peir_signal_payload(candidate, {
        "signal_id": 7, "generation": 2, "revision": 3,
    })

    assert payload["signal_id"] == "kings:7:g2:r3"
    assert payload["entry_price"] == 100.0
    assert payload["metadata"]["entry_low"] == 99.0
    assert payload["metadata"]["entry_high"] == 101.0
    assert payload["metadata"]["revision"] == 3


def test_kings_lifecycle_mapping_is_complete_and_excludes_superseded():
    manager = KingsManager.__new__(KingsManager)
    manager.store = SimpleNamespace(recent_signals=lambda limit: [
        {
            "id": 8, "symbol": "AAVEUSDT", "side": "SHORT",
            "status": "ACTIONABLE_SIGNAL", "lifecycle_status": "ACTIVE",
            "revision": 1, "generation": 1,
            "payload": json.dumps({
                "entry_low": 90, "entry_high": 91, "stop": 94,
                "targets": [87, 85], "status": "ACTIONABLE_SIGNAL",
            }),
        },
        {"id": 9, "lifecycle_status": "SUPERSEDED"},
    ])
    payload = manager._peir_lifecycle_payload(
        "2026-12-29T14:00:00+00:00",
        {"symbols": {"AAVEUSDT": {"price": 89.5}}},
    )

    assert len(payload["signals"]) == 1
    assert payload["signals"][0]["signal_id"] == "kings:8:g1:r1"
    assert payload["signals"][0]["current_price"] == 89.5


def test_kings_edge_mapping_is_explicitly_unverified_and_paper_only():
    manager = KingsManager.__new__(KingsManager)
    manager.store = SimpleNamespace(performance=lambda: {
        "opportunities": 7, "trades": 2, "realized_pnl": 1.25, "win_rate": 50.0,
    })
    payload = manager._peir_edge_payload("2026-12-29T14:00:00+00:00")

    assert payload["snapshot_id"] == "kings:edge:2026-12-29T14:00:00_00:00"
    assert payload["sample_count"] == 7
    assert payload["closed_trades"] == 2
    assert payload["win_rate"] == 0.5
    assert payload["status"] == "NOT_VERIFIED"
    assert payload["deployment_status"] == "PAPER"


def test_kings_lifecycle_filters_signal_revisions_not_registered_with_peir():
    manager = KingsManager.__new__(KingsManager)
    manager._peir_signal_ids = {"kings:8:g1:r1"}
    manager.store = SimpleNamespace(recent_signals=lambda limit: [
        {
            "id": 8, "symbol": "AAVEUSDT", "side": "SHORT",
            "status": "ACTIONABLE_SIGNAL", "lifecycle_status": "ACTIVE",
            "revision": 1, "generation": 1,
            "payload": json.dumps({
                "entry_low": 90, "entry_high": 91, "stop": 94,
                "targets": [87, 85], "status": "ACTIONABLE_SIGNAL",
            }),
        },
        {
            "id": 9, "symbol": "NEARUSDT", "side": "LONG",
            "status": "ACTIONABLE_SIGNAL", "lifecycle_status": "ACTIVE",
            "revision": 1, "generation": 1,
            "payload": json.dumps({
                "entry_low": 10, "entry_high": 11, "stop": 9,
                "targets": [12, 13], "status": "ACTIONABLE_SIGNAL",
            }),
        },
    ])

    payload = manager._peir_lifecycle_payload(
        "2026-12-29T14:00:00+00:00",
        {"symbols": {"AAVEUSDT": {"price": 89.5}}},
    )

    assert [item["signal_id"] for item in payload["signals"]] == [
        "kings:8:g1:r1"
    ]


def test_publisher_failure_is_observable_and_does_not_raise_to_scan():
    manager = KingsManager.__new__(KingsManager)
    manager.peir = SimpleNamespace(
        send_signal=lambda payload: (_ for _ in ()).throw(
            PeirClientTransportError("timeout")
        )
    )
    manager._peir_state = {
        "status": "CONFIGURED", "last_success_at": None,
        "last_failure_at": None, "last_error": None,
        "consecutive_failures": 0, "signals_published": 0,
        "lifecycle_published": 0,
    }
    summary = {"peir": {"signals_published": 0, "lifecycle_published": 0, "failures": 0}}
    candidate = SimpleNamespace(
        symbol="NEARUSDT", side="LONG", method="BREAKOUT_RETEST",
        grade="A", entry_low=99.0, entry_high=101.0, stop=95.0,
        targets=[105.0, 110.0], structural_invalidation=94.0,
        rationale="validated setup", status="ACTIONABLE_SIGNAL",
        created_at=datetime.now(timezone.utc).isoformat(),
    )

    asyncio.run(manager._publish_peir_signal(
        candidate, {"signal_id": 7, "generation": 1, "revision": 1}, summary
    ))

    assert summary["peir"]["failures"] == 1
    assert manager.peir_health()["status"] == "DEGRADED"
    assert manager.peir_health()["last_error"] == "PeirClientTransportError"
