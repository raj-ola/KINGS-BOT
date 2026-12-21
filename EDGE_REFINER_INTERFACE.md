# KINGS-local Edge Refiner interface

`kings.edge_refiner.EdgeRefiner` is a one-shot, observation-only boundary.

- `ingest_kings_sqlite(path, dataset_id=...)` opens the source database with
  SQLite `mode=ro` and writes only to the refiner database.
- `ingest_records(records, dataset_id=..., source_kind=...)` accepts explicitly
  supplied evidence using the versioned normalized event fields.
- `report()` returns versioned metrics and evidence-coverage limitations.
- `build_proposal(...)` creates a `PENDING_HUMAN` proposal with the required
  validation, leakage, risk, and rollback fields.
- `write_reports(...)` writes a JSON and Markdown report.

Provider freshness defaults to 90 seconds. `--stale-after-seconds` overrides
the batch threshold; stale, failed, or incomplete provider inputs mark grouped
metrics as `INSUFFICIENT_EVIDENCE`.

The refiner has no server, scheduler, order client, deployment hook, config
writer, credential reader, or strategy-rule writer. Every proposal requires a
human approval status transition outside this module; proposal creation itself
never approves it.
