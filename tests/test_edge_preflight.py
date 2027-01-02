from scripts.edge_preflight import main


def _export(path):
    path.write_text(
        '{"source_bot":"KINGS","snapshot_id":"s1","edge_id":"kings-edge",'
        '"edge_version":"kings-edge.v1","measured_at":"2027-01-01T00:00:00+00:00",'
        '"sample_count":1,"closed_trades":0,"status":"NOT_VERIFIED",'
        '"deployment_status":"PAPER","source":"BOT_ATTESTED"}\n',
        encoding="utf-8",
    )


def test_edge_preflight_accepts_readable_export_and_separate_outputs(tmp_path, capsys):
    export = tmp_path / "peir-export.jsonl"
    _export(export)

    assert main([
        "--peir-export", str(export),
        "--evidence-db", str(tmp_path / "edge" / "evidence.sqlite3"),
        "--report-dir", str(tmp_path / "edge" / "reports"),
    ]) == 0
    payload = capsys.readouterr().out
    assert '"status": "PASS"' in payload
    assert '"observation_only": true' in payload


def test_edge_preflight_rejects_missing_export(tmp_path, capsys):
    assert main([
        "--peir-export", str(tmp_path / "missing.jsonl"),
        "--evidence-db", str(tmp_path / "edge" / "evidence.sqlite3"),
        "--report-dir", str(tmp_path / "edge" / "reports"),
    ]) == 1
    assert '"status": "FAIL"' in capsys.readouterr().out
