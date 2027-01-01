from scripts.edge_preflight import main

from kings.storage import Store


def test_edge_preflight_accepts_readable_source_and_separate_outputs(tmp_path, capsys):
    source = tmp_path / "kings.sqlite3"
    store = Store(source)
    store.close()

    assert main([
        "--source-db", str(source),
        "--evidence-db", str(tmp_path / "edge" / "evidence.sqlite3"),
        "--report-dir", str(tmp_path / "edge" / "reports"),
    ]) == 0
    payload = capsys.readouterr().out
    assert '"status": "PASS"' in payload
    assert '"observation_only": true' in payload


def test_edge_preflight_rejects_missing_source(tmp_path, capsys):
    assert main([
        "--source-db", str(tmp_path / "missing.sqlite3"),
        "--evidence-db", str(tmp_path / "edge" / "evidence.sqlite3"),
        "--report-dir", str(tmp_path / "edge" / "reports"),
    ]) == 1
    assert '"status": "FAIL"' in capsys.readouterr().out
