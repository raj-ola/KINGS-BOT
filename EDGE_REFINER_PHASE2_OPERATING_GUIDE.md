# EDGE REFINER — PHASE 2A OPERATING GUIDE

**Operating mode:** Local Docker; isolated, read-only, advisory and validation-only
**Approved bot:** KINGS only
**Collection:** PEIR JSON/JSONL export, every 300 seconds, bounded single-flight
**Retention:** 30 days on the separate Edge evidence volume
**Deployment status:** Code/tests complete; activation awaits a genuine export

## Safe input path

Use `EdgeRefiner.ingest_peir_export(...)` with a bounded, read-only JSON or
JSONL PEIR projection/export. It enforces an 8 MiB default file limit and
writes only to the Edge evidence database. Direct mappings may instead use
`EdgeRefiner.ingest_peir_snapshots(...)`.

```python
from kings.edge_refiner import EdgeRefiner

refiner = EdgeRefiner()
try:
    result = refiner.ingest_peir_export(
        "./approved-peir-export.jsonl",
        dataset_id="peir-export-YYYY-MM-DD",
    )
    report = refiner.report()
finally:
    refiner.store.close()
```

## Interpretation

- `ACCEPTED` means the record passed structural validation; it may still be
  `INSUFFICIENT_EVIDENCE`.
- `DUPLICATE` means the same identity and raw content were already stored.
- `CONFLICT` means the same identity arrived with different content; the first
  record remains authoritative in the local evidence store.
- `REJECTED` means attribution or structural validation failed.
- `BOT_ATTESTED` is not independently verified profitability evidence.

## Required operating controls

- Keep the PEIR input read-only and bounded.
- Use a stable dataset ID and source cursor for every collection batch.
- Review `peir_snapshot_intake` before analysis.
- Do not treat missing period, cost, instrument, or outcome fields as zero.
- The approved continuous worker reads only the mounted export; it fails closed
  when the export is missing, empty, malformed, or oversized.
- Do not allow the Edge component to receive exchange or bot execution
  credentials.
- Keep all proposals `PENDING_HUMAN` until a separate owner decision.
- No PEIR writes, orders, strategy changes, or automatic recommendations are
  available in this operating mode.

## Recovery

If a batch fails, retain the local audit record, do not overwrite prior
snapshots, and retry only through a bounded owner-approved collection run.
Rollback is removal of the new Edge artifact/report version or stopping the
Edge service; it never edits PEIR, KINGS state, strategies, or orders.
