# KINGS-local Edge Refiner interface

`kings.edge_refiner.EdgeRefiner` is an observation-only boundary. The approved
recurring mode is KINGS-only, local Docker, and consumes a mounted PEIR
JSON/JSONL export every five minutes through a bounded single-flight worker.

- `ingest_kings_sqlite(path, dataset_id=...)` remains an explicit one-shot
  diagnostic adapter only; it is not used by the recurring operating mode or
  the container input boundary.
- `ingest_records(records, dataset_id=..., source_kind=...)` accepts explicitly
  supplied evidence using the versioned normalized event fields.
- `report()` returns versioned metrics and evidence-coverage limitations.
- `build_proposal(...)` creates a `PENDING_HUMAN` proposal with the required
  validation, leakage, risk, and rollback fields.
- `write_reports(...)` writes a JSON and Markdown report.

Provider freshness defaults to 90 seconds. `--stale-after-seconds` overrides
the batch threshold; stale, failed, or incomplete provider inputs mark grouped
metrics as `INSUFFICIENT_EVIDENCE`.

The recurring worker has no PEIR write client, order client, deployment hook,
config writer, credential reader, or strategy-rule writer. Every proposal
requires a human approval status transition outside this module; proposal
creation itself never approves it, and the recurring worker creates no
automatic recommendations.

The HTTP service leaves `/live` unauthenticated because it exposes only
liveness. `/ready`, `/health`, and `/report` require a protected bearer token
from `KINGS_EDGE_API_TOKEN`; the token is never returned in health or report
payloads.

## Phase 2A PEIR snapshot foundation

`EdgeRefiner.ingest_peir_snapshots(...)` accepts a supplied read-only PEIR
projection. It performs no network call and has no PEIR write path. Each
record is validated against the bounded `edge-performance.v1` contract, hashed
from the raw input, normalized, and stored in the isolated evidence database.

`EdgeRefiner.ingest_peir_export(...)` adds a bounded local JSON/JSONL file
adapter for an approved PEIR export. It enforces an 8 MiB default input limit,
assigns deterministic source cursors, and records a source-file hash. It does
not fetch a URL or write to PEIR. `EdgeRefinerWorker` invokes this adapter once
per five-minute interval, skips overlapping runs, and fails closed when the
export is missing, empty, malformed, or oversized.

The `peir_snapshots` table preserves validation status, provenance, source
cursor, normalized data, and validation detail. Repeating an identical
snapshot is recorded as `DUPLICATE`; reusing an identity with different data
is recorded as `CONFLICT` and never overwrites the first record. Missing
period, baseline, instrument, or outcome provenance is retained as
`INSUFFICIENT_EVIDENCE`, not converted into a zero or a profitability claim.

The worker writes only to a separate Edge evidence volume and applies 30-day
retention to local evidence, reports, audit rows, and run history. This mode
does not modify PEIR, place orders, or change KINGS strategy, risk, credentials,
or execution state.
