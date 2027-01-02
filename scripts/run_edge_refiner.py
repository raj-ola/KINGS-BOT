#!/usr/bin/env python3
"""Run one isolated Edge Refiner collection/report pass."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kings.edge_refiner import EdgeRefiner, EdgeRefinerConfig

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--peir-export", required=True,
                    help="read-only PEIR .json or .jsonl export")
parser.add_argument("--evidence-db", default=None)
parser.add_argument("--report-dir", default=None)
parser.add_argument("--stale-after-seconds", type=int, default=None,
                    help="Provider freshness limit; defaults to 90 seconds")
parser.add_argument("--proposal-weakness")
parser.add_argument("--proposed-change")
parser.add_argument("--affected-component")
parser.add_argument("--review-date")
parser.add_argument("--expiry-date")
args = parser.parse_args()
base = EdgeRefinerConfig.from_env()
config = EdgeRefinerConfig(
    peir_export_path=args.peir_export,
    peir_export_max_bytes=base.peir_export_max_bytes,
    evidence_db_path=args.evidence_db or base.evidence_db_path,
    report_dir=args.report_dir or base.report_dir,
    min_sample_size=base.min_sample_size,
    stale_after_seconds=args.stale_after_seconds or base.stale_after_seconds,
    bot_name=base.bot_name,
)
refiner = EdgeRefiner(config)
try:
    counts = refiner.ingest_peir_export(
        args.peir_export,
        max_bytes=config.peir_export_max_bytes,
    )
    report = refiner.report()
    proposal_args = (args.proposal_weakness, args.proposed_change, args.affected_component, args.review_date, args.expiry_date)
    if any(proposal_args) and not all(proposal_args):
        parser.error("all five proposal options are required together")
    proposal = None
    proposal_id = None
    if all(proposal_args):
        proposal = refiner.build_proposal(
            report, observed_weakness=args.proposal_weakness,
            proposed_change=args.proposed_change,
            affected_component=args.affected_component,
            review_date=args.review_date, expiry_date=args.expiry_date,
        )
        proposal_id = refiner.store.save_proposal(proposal)
    paths = refiner.write_reports(report, proposal=proposal)
    print(json.dumps({"ingested": counts, "proposal_id": proposal_id, "report": str(paths[0]), "markdown": str(paths[1]), "evidence_db": str(config.evidence_db_path)}, indent=2))
finally:
    refiner.store.close()
