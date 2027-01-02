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

from kings.edge_refiner import EdgeRefinerConfig


def validate(config: EdgeRefinerConfig) -> dict[str, object]:
    errors: list[str] = []
    export = Path(config.peir_export_path).resolve()
    evidence = Path(config.evidence_db_path).resolve()
    reports = Path(config.report_dir).resolve()

    if config.interval_seconds != 300:
        errors.append("KINGS_EDGE_INTERVAL_SECONDS must be exactly 300 for the approved mode")
    if export == evidence:
        errors.append("PEIR export and evidence databases must be separate files")
    if export.suffix.lower() not in {".json", ".jsonl"}:
        errors.append("PEIR export must use .json or .jsonl")
    if not export.is_file():
        errors.append("PEIR read-only JSON/JSONL export does not exist")
    elif export.stat().st_size > config.peir_export_max_bytes:
        errors.append("PEIR export exceeds the configured byte limit")
    else:
        try:
            with export.open("r", encoding="utf-8") as handle:
                handle.read(1)
        except (OSError, UnicodeError) as exc:
            errors.append(f"PEIR export is not readable: {type(exc).__name__}")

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
        "source_kind": "PEIR_READ_ONLY_JSON_EXPORT",
        "peir_export_path": str(export),
        "peir_export_max_bytes": config.peir_export_max_bytes,
        "evidence_db_path": str(evidence),
        "report_dir": str(reports),
        "interval_seconds": config.interval_seconds,
        "single_flight": True,
        "retention_days": config.run_retention_days,
        "no_peir_writes": True,
        "no_orders": True,
        "no_strategy_changes": True,
        "automatic_recommendations": False,
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--peir-export", default=None)
    parser.add_argument("--evidence-db", default=None)
    parser.add_argument("--report-dir", default=None)
    args = parser.parse_args(argv)
    try:
        config = EdgeRefinerConfig.from_env()
        overrides = {
            "peir_export_path": args.peir_export or config.peir_export_path,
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
