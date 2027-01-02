import json
import sqlite3

import pytest

from kings.edge_refiner import (
    EdgeEvidenceStore,
    EdgeRefiner,
    EdgeRefinerConfig,
    KingsSQLiteReader,
)


def make_refiner(tmp_path, minimum=3):
    config = EdgeRefinerConfig(
        evidence_db_path=str(tmp_path / "evidence.sqlite3"),
        report_dir=str(tmp_path / "reports"),
        min_sample_size=minimum,
    )
    return EdgeRefiner(config)


def test_normal_evidence_generates_json_and_markdown(tmp_path):
    refiner = make_refiner(tmp_path)
    try:
        refiner.ingest_records([
            {"event_type": "GENERATED", "symbol": "NEARUSDT", "side": "LONG", "method": "4H_TEST"},
            {"event_type": "ACCEPTED_QUALIFIED", "symbol": "NEARUSDT", "side": "LONG", "method": "4H_TEST"},
            {"event_type": "CONFIRMED_OUTCOME", "source_id": "trade:1", "symbol": "NEARUSDT", "side": "LONG", "method": "4H_TEST", "outcome": "WIN"},
            {"event_type": "CONFIRMED_OUTCOME", "source_id": "trade:2", "symbol": "NEARUSDT", "side": "LONG", "method": "4H_TEST", "outcome": "LOSS"},
            {"event_type": "CONFIRMED_OUTCOME", "source_id": "trade:3", "symbol": "NEARUSDT", "side": "LONG", "method": "4H_TEST", "outcome": "WIN"},
        ], dataset_id="fixture")
        report = refiner.report()
        paths = refiner.write_reports(report)
        assert paths[0].exists() and paths[1].exists()
        assert json.loads(paths[0].read_text())["profitability_claim"] is False
        assert len(report["evidence_fingerprint"]) == 64
        assert len(report["dataset_hashes"]["fixture"]) == 64
        assert report["metrics"][0]["outcome_sample"] == 3
    finally:
        refiner.store.close()


def test_long_short_symmetry_and_insufficient_samples(tmp_path):
    refiner = make_refiner(tmp_path, minimum=2)
    try:
        refiner.ingest_records([
            {"event_type": "CONFIRMED_OUTCOME", "symbol": "NEARUSDT", "side": "LONG", "engine": "4H", "method": "M", "outcome": "WIN"},
            {"event_type": "CONFIRMED_OUTCOME", "symbol": "AAVEUSDT", "side": "SHORT", "engine": "4H", "method": "M", "outcome": "LOSS"},
        ], dataset_id="directions")
        metrics = refiner.report()["metrics"]
        assert {(row["symbol"], row["direction"]) for row in metrics} == {("NEARUSDT", "LONG"), ("AAVEUSDT", "SHORT")}
        assert all(row["insufficient_evidence"] for row in metrics)
    finally:
        refiner.store.close()


def test_metrics_keep_confirmed_and_paper_cohorts_separate(tmp_path):
    refiner = make_refiner(tmp_path, minimum=1)
    try:
        refiner.ingest_records([
            {"event_type": "CONFIRMED_OUTCOME", "symbol": "NEARUSDT", "side": "LONG", "engine": "4H", "method": "M", "outcome": "WIN"},
            {"event_type": "PAPER_OUTCOME", "symbol": "NEARUSDT", "side": "LONG", "engine": "4H", "method": "M", "outcome": "LOSS", "paper_simulation": True},
        ], dataset_id="mixed-cohort")
        metrics = refiner.report()["metrics"]
        assert {(row["execution_class"], row["outcome_sample"], row["win_rate"]) for row in metrics} == {
            ("CONFIRMED", 1, 1.0), ("PAPER", 1, 0.0),
        }
    finally:
        refiner.store.close()


def test_missing_stale_provider_failure_and_runtime_fields_are_retained(tmp_path):
    refiner = make_refiner(tmp_path)
    try:
        refiner.ingest_records([
            {"event_type": "PROVIDER_HEALTH", "provider": "BINANCE", "freshness_seconds": 120, "latency_ms": 350, "missing_inputs": ["ticker"]},
            {"event_type": "PROVIDER_HEALTH", "provider": "BINGX", "payload": {"status": "FAILURE", "error": "timeout"}},
            {"event_type": "STALE_INPUT", "provider": "BINANCE", "freshness_seconds": 1800},
            {"event_type": "RUNTIME_HEALTH", "missing_inputs": ["completed_4h"], "payload": {"status": "PARTIAL"}},
        ], dataset_id="health")
        events = refiner.store.events()
        assert any(row["freshness_seconds"] == 120 for row in events)
        assert any("ticker" in row["missing_inputs_json"] for row in events)
        assert any("timeout" in row["payload_json"] for row in events)
        assert any(row["event_type"] == "STALE_INPUT" for row in events)
        assert any(row["validity_status"] == "STALE" for row in events)
    finally:
        refiner.store.close()


def test_stale_provider_makes_grouped_evidence_insufficient(tmp_path):
    refiner = make_refiner(tmp_path, minimum=1)
    try:
        refiner.ingest_records([
            {"event_type": "CONFIRMED_OUTCOME", "source_id": "trade:1", "symbol": "NEARUSDT", "side": "LONG", "engine": "4H", "method": "M", "outcome": "WIN"},
            {"event_type": "PROVIDER_HEALTH", "provider": "BINANCE", "freshness_seconds": 91, "observed_at": "2026-12-19T07:00:00+00:00", "status": "OK"},
        ], dataset_id="stale-provider")
        report = refiner.report()
        row = report["metrics"][0]
        assert report["freshness_protection"]["stale_after_seconds"] == 90
        assert report["freshness_protection"]["stale_provider_observations"] == 1
        assert row["insufficient_evidence"] is True
        assert "STALE" in row["input_health_issues"]
    finally:
        refiner.store.close()


def test_duplicates_are_append_only_and_deduplicated(tmp_path):
    refiner = make_refiner(tmp_path)
    try:
        event = {"event_type": "NEAR_MISS", "symbol": "AAVEUSDT", "side": "SHORT", "method": "M"}
        assert refiner.ingest_records([event], dataset_id="d")["NEAR_MISS"] == 1
        assert refiner.ingest_records([event], dataset_id="d")["NEAR_MISS"] == 1
        assert len(refiner.store.events()) == 1
        audit = refiner.store.db.execute("SELECT action FROM audit_log ORDER BY id").fetchall()
        assert [row[0] for row in audit] == ["EVIDENCE_APPEND", "EVIDENCE_DUPLICATE"]
    finally:
        refiner.store.close()


def test_kings_sqlite_read_only_flow_collects_lifecycle_provider_and_alerts(tmp_path):
    source_path = tmp_path / "kings.sqlite3"
    db = sqlite3.connect(source_path)
    db.executescript("""
      CREATE TABLE signals(id INTEGER, symbol TEXT, side TEXT, method TEXT, lifecycle_status TEXT, payload TEXT, created_at TEXT, updated_at TEXT);
      CREATE TABLE signal_events(id INTEGER, signal_id INTEGER, event_type TEXT, created_at TEXT, snapshot_json TEXT);
      CREATE TABLE trades(id INTEGER, symbol TEXT, side TEXT, source_signal_method TEXT, source_signal_snapshot TEXT, outcome TEXT, status TEXT, engine TEXT);
      CREATE TABLE scan_runs(id INTEGER, started_at TEXT, finished_at TEXT, status TEXT, summary TEXT);
      CREATE TABLE notification_deliveries(dedupe_key TEXT, status TEXT, created_at TEXT, sent_at TEXT);
    """)
    db.execute("INSERT INTO signals VALUES(1,'NEARUSDT','SHORT','4H_M','EXPIRED','{\"entry_low\": 1, \"stop\": 2}','2026-01-01','2026-01-02')")
    db.execute("INSERT INTO signal_events VALUES(1,1,'MISSED','2026-01-02','{\"symbol\":\"NEARUSDT\",\"side\":\"SHORT\",\"method\":\"4H_M\"}')")
    db.execute("INSERT INTO trades VALUES(1,'NEARUSDT','SHORT','4H_M','{}','LOSS','CLOSED','4H')")
    db.execute("INSERT INTO scan_runs VALUES(1,'2026-01-01','2026-01-01','PARTIAL','{\"providers\": {\"BINGX\": \"FAILURE\"}}')")
    db.execute("INSERT INTO notification_deliveries VALUES('a','FAILED','2026-01-01',NULL)")
    db.commit(); db.close()
    refiner = make_refiner(tmp_path)
    try:
        counts = refiner.ingest_kings_sqlite(source_path)
        assert counts["MISSED"] == 1
        report = refiner.report()
        assert report["event_counts"]["EXPIRED"] == 1
        assert report["event_counts"]["ALERT_DELIVERY"] == 1
        summary = report["deterministic_summary"]
        assert summary["lifecycle_counts"]["EXPIRED"] == 1
        assert summary["alert_delivery"]["status_counts"] == {"FAILED": 1}
        assert summary["provider_health"]["status_counts"] == {"FAILURE": 1}
    finally:
        refiner.store.close()


def test_kings_sqlite_source_is_query_only_and_byte_unchanged(tmp_path):
    source_path = tmp_path / "kings-read-only.sqlite3"
    db = sqlite3.connect(source_path)
    db.execute(
        "CREATE TABLE signals(id INTEGER, symbol TEXT, side TEXT, method TEXT, "
        "lifecycle_status TEXT, payload TEXT, created_at TEXT, updated_at TEXT)"
    )
    db.execute(
        "INSERT INTO signals VALUES(1, 'NEARUSDT', 'LONG', '4H_TEST', "
        "'ACTIVE', '{}', '2026-12-20T00:00:00Z', '2026-12-20T00:00:00Z')"
    )
    db.commit()
    db.close()
    before = source_path.read_bytes()

    reader = KingsSQLiteReader(source_path)
    try:
        assert reader.connection.execute("PRAGMA query_only").fetchone()[0] == 1
        with pytest.raises(sqlite3.OperationalError):
            reader.connection.execute("INSERT INTO signals VALUES(2, 'AAVEUSDT', 'SHORT', 'M', 'ACTIVE', '{}', '', '')")
    finally:
        reader.close()

    refiner = make_refiner(tmp_path)
    try:
        assert refiner.ingest_kings_sqlite(source_path)["GENERATED"] == 1
    finally:
        refiner.store.close()

    assert source_path.read_bytes() == before


def test_deterministic_summary_keeps_long_short_and_paper_separate(tmp_path):
    refiner = make_refiner(tmp_path, minimum=2)
    try:
        refiner.ingest_records([
            {"event_type": "GENERATED", "symbol": "NEARUSDT", "side": "LONG", "method": "M"},
            {"event_type": "REJECTED", "symbol": "NEARUSDT", "side": "LONG", "method": "M"},
            {"event_type": "CONFIRMED_OUTCOME", "symbol": "NEARUSDT", "side": "LONG", "method": "M", "outcome": "WIN"},
            {"event_type": "PAPER_OUTCOME", "symbol": "AAVEUSDT", "side": "SHORT", "method": "M", "outcome": "LOSS", "paper_simulation": True},
            {"event_type": "PROVIDER_HEALTH", "provider": "BINANCE", "status": "OK", "freshness_seconds": 4, "latency_ms": 25},
            {"event_type": "ALERT_DELIVERY", "outcome": "SENT"},
            {"event_type": "ALERT_DELIVERY", "outcome": "FAILED"},
            {"event_type": "RESTART"},
        ], dataset_id="summary")
        summary = refiner.report()["deterministic_summary"]
        assert summary["direction_summary"]["LONG"]["confirmed_outcomes"] == 1
        assert summary["direction_summary"]["LONG"]["paper_outcomes"] == 0
        assert summary["direction_summary"]["SHORT"]["confirmed_outcomes"] == 0
        assert summary["direction_summary"]["SHORT"]["paper_outcomes"] == 1
        assert summary["direction_summary"]["LONG"]["win_rate"] == 1.0
        assert summary["provider_health"]["latency_ms_min"] == 25.0
        assert summary["provider_health"]["freshness_seconds_max"] == 4.0
        assert summary["alert_delivery"]["failure_count"] == 1
        assert summary["runtime_health"]["event_type_counts"] == {"RESTART": 1}
    finally:
        refiner.store.close()


def test_calibration_keeps_confirmed_and_paper_cohorts_separate(tmp_path):
    refiner = make_refiner(tmp_path, minimum=2)
    try:
        records = []
        for event_type, outcome, side in (
            ("CONFIRMED_OUTCOME", "WIN", "LONG"),
            ("CONFIRMED_OUTCOME", "LOSS", "LONG"),
            ("PAPER_OUTCOME", "WIN", "SHORT"),
            ("PAPER_OUTCOME", "LOSS", "SHORT"),
        ):
            records.append({
                "event_type": event_type,
                "symbol": "NEARUSDT",
                "side": side,
                "method": "4H_BREAKOUT_RETEST",
                "engine": "4H",
                "outcome": outcome,
                "entry_price": 100,
                "initial_stop_price": 90,
                "quantity": 1,
                "realized_pnl": 10 if outcome == "WIN" else -10,
                "source_signal_snapshot": {"method": "4H_BREAKOUT_RETEST", "engine": "4H", "grade": "RULE-QUALIFIED"},
            })
        refiner.ingest_records(records, dataset_id="calibration")
        calibration = refiner.report()["calibration"]
        assert calibration["probability_calibration_available"] is False
        assert calibration["confirmed_outcome_count"] == 2
        assert calibration["paper_outcome_count"] == 2
        assert {row["execution_class"] for row in calibration["rows"]} == {"CONFIRMED", "PAPER"}
        assert all(row["gross_r_sample_size"] == 2 for row in calibration["rows"])
        assert calibration["long_short_coverage"]["NEARUSDT"]["status"] == "MISSING_SHORT"
    finally:
        refiner.store.close()


def test_proposal_has_required_fields_and_rollback_metadata(tmp_path):
    refiner = make_refiner(tmp_path)
    try:
        report = refiner.report()
        proposal = refiner.build_proposal(report, observed_weakness="Insufficient SHORT sample", proposed_change="Observe a filter hypothesis", affected_component="strategy-review-only", review_date="2027-01-01", expiry_date="2027-02-01")
        proposal_id = refiner.store.save_proposal(proposal)
        paths = refiner.write_reports(report, proposal=proposal)
        assert proposal_id == 1
        assert proposal["approval_status"] == "PENDING_HUMAN"
        assert proposal["rollback_plan"]["reversible"] is True
        assert proposal["proposal_version"] == "1.0.0"
        assert proposal["baseline_version"] == "UNPINNED"
        assert proposal["evidence_fingerprint"] == report["evidence_fingerprint"]
        assert 'PENDING_HUMAN' in paths[1].read_text()
        assert set(proposal) >= {"bot_name", "refiner_version", "evidence_window", "dataset_ids", "observed_weakness", "supporting_metrics", "proposed_change", "affected_component", "expected_impact", "required_sample_size", "validation_plan", "leakage_checks", "risks", "rollback_plan", "approval_status", "created_at", "review_date", "expiry_date"}
    finally:
        refiner.store.close()

