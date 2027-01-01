#!/usr/bin/env python3
"""Validate the isolated KINGS Edge Engine runtime contract before launch."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kings.edge_refiner import EdgeRefinerConfig, KingsSQLiteReader


def validate(config: EdgeRefinerConfig) -> dict[str, object]:
    errors: list[str] = []
    source = Path(config.source_db_path).resolve()
    evidence = Path(config.evidence_db_path).resolve()
    reports = Path(config.report_dir).resolve()

    if config.interval_seconds < 30:
        errors.append("KINGS_EDGE_INTERVAL_SECONDS must be at least 30")
    if source == evidence:
        errors.append("source and evidence databases must be separate files")
    if not source.is_file():
        errors.append("KINGS source database does not exist")
    else:
        reader = None
        try:
            reader = KingsSQLiteReader(source)
            if reader.connection.execute("PRAGMA query_only").fetchone()[0] != 1:
                errors.append("source database is not query-only")
        except (OSError, ValueError, RuntimeError) as exc:
            errors.append(f"source database is not readable: {type(exc).__name__}")
        finally:
            if reader is not None:
                reader.close()

    try:
        evidence.parent.mkdir(parents=True, exist_ok=True)
        reports.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=reports, prefix=".edge-preflight-", delete=True):
            pass
    except OSError as exc:
        errors.append(f"edge-data is not writable: {type(exc).__name__}")

    return {
        "status": "PASS" if not errors else "FAIL",
        "bot": "KINGS",
        "observation_only": True,
        "source_db_path": str(source),
        "evidence_db_path": str(evidence),
        "report_dir": str(reports),
        "interval_seconds": config.interval_seconds,
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-db", default=None)
    parser.add_argument("--evidence-db", default=None)
    parser.add_argument("--report-dir", default=None)
    args = parser.parse_args(argv)
    try:
        config = EdgeRefinerConfig.from_env()
        overrides = {
            "source_db_path": args.source_db or config.source_db_path,
            "evidence_db_path": args.evidence_db or config.evidence_db_path,
            "report_dir": args.report_dir or config.report_dir,
        }
        result = validate(replace(config, **overrides))
    except (OSError, ValueError) as exc:
        result = {
            "status": "FAIL",
            "bot": "KINGS",
            "observation_only": True,
            "errors": [f"configuration error: {type(exc).__name__}: {exc}"],
        }
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
