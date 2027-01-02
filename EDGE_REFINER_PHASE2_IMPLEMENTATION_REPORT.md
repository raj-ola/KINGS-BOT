# EDGE REFINER — PHASE 2 IMPLEMENTATION REPORT

**Phase:** 2A — Read-only Data Foundation
**Status:** `IMPLEMENTED LOCALLY — ACTIVATION BLOCKED ON GENUINE PEIR EXPORT`
**Operating-mode authorization:** Local Docker; KINGS only; read-only JSON/JSONL export; 5-minute single-flight; separate evidence volume; 30-day retention
**Implementation time:** 2027-01-01
**Pilot scope:** KINGS only; NEARUSDT and AAVEUSDT remain the approved universe

**Current verification:** No genuine PEIR export file is available in the
workspace. No synthetic record was promoted as live evidence. Preflight fails
closed with `PEIR read-only JSON/JSONL export does not exist`.

## Implemented slice

The smallest useful Phase 2A foundation is now implemented in the isolated
KINGS Edge repository:

- `kings/edge_contract.py` validates the bounded `edge-performance.v1`
  snapshot contract without network access or PEIR writes.
- Raw snapshot hashes are recorded before normalization.
- Timestamps are normalized to UTC and structural fields are validated.
- Missing period, baseline, instrument, dataset, or outcome provenance is
  retained as `INSUFFICIENT_EVIDENCE`; it is never converted into a zero.
- `EdgeEvidenceStore` now has an append-only `peir_snapshots` table holding the
  dataset, raw hash, normalized record, validation detail, provenance, source
  cursor, and ingestion time.
- Duplicate identities are recorded as `DUPLICATE`.
- Reused identities with different content are recorded as `CONFLICT` and the
  original record is not overwritten.
- `EdgeRefiner.ingest_peir_snapshots(...)` accepts a supplied read-only PEIR
  projection for bounded local ingestion.
- `EdgeRefiner.ingest_peir_export(...)` accepts a bounded local JSON or JSONL
  PEIR export, enforces an 8 MiB default limit, records deterministic source
  cursors, and hashes the source file.
- The regular report exposes a compact PEIR snapshot-intake summary.
- `EdgeRefinerWorker` now consumes only the mounted read-only PEIR export in
  recurring mode, every 300 seconds, with overlap skipping and bounded run
  health.
- Local retention prunes evidence, snapshots, proposals, audit rows, and run
  history after 30 days.
- Preflight rejects missing/oversized/wrong-format exports and any interval
  other than 300 seconds.

## Boundary preserved

The implementation has no PEIR client, PEIR write path, credential reader,
order client, strategy writer, configuration writer, deployment hook, or
cross-bot access. Recurring collection reads only the mounted export and
writes only the separate Edge evidence volume. It creates no automatic
recommendations.

## Not implemented in this slice

- No PEIR API or schema modification.
- No live PEIR API collection; the real export input is not yet available.
- No provider-fill reconciliation.
- No baseline freeze or performance conclusion.
- No recommendation promotion.
- No Edge deployment or service restart; activation remains blocked on
  successful preflight against the genuine export.
- No strategy, risk, execution, credential, or trading-bot modification.

## Next controlled package

The operating-mode decision has now approved the exact read-only export
interface, five-minute cadence, single-flight policy, 30-day retention,
separate evidence volume, and no-write safety boundary. Activation still
requires a genuine export file and local container verification. Phase 2B
baseline measurement must wait for independently reconciled closed outcomes.
