# KINGS Edge Refiner runbook

This is a manually invoked, observation-only batch. It must not be started as
a continuously running service.

```bash
python scripts/run_edge_refiner.py \
  --kings-db /data/kings.sqlite3 \
  --evidence-db /data/edge-refiner/evidence.sqlite3 \
  --report-dir /data/edge-refiner/reports \
  --stale-after-seconds 90
```

The default provider freshness threshold is 90 seconds. It can also be kept in
`config.example.json` or overridden with `--stale-after-seconds`. Provider
observations beyond the threshold, failed provider status, and incomplete
inputs force affected grouped evidence to `INSUFFICIENT_EVIDENCE`.

The source database is opened read-only. The evidence database and report
directory are separate from KINGS state. Review the JSON and Markdown outputs,
then review the append-only `audit_log` and `proposals` tables. A proposal must
remain `PENDING_HUMAN` until an explicitly authorized human review. No proposal
automatically edits live, paper, staging, strategy, risk, credentials, or
deployment state.

Interpretation rules: LONG and SHORT are separate; NEARUSDT and AAVEUSDT are
the only accepted symbols; observed touches are not fills; paper results are
labeled when present; missing source evidence is unavailable; insufficient
sample is not a weakness; no report claims profitability from a small sample.

Operational checks are limited to inspecting generated files and SQLite rows.
Do not deploy, restart, place orders, or alter KINGS configuration as part of
this runbook.
