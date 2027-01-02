# EDGE REFINER — PHASE 2 TEST EVIDENCE

**Status:** `PASS — LOCAL PHASE 2A OPERATING-MODE IMPLEMENTATION`
**Environment:** Windows local KINGS Edge worktree; synthetic/replay fixtures only
**Test time:** 2027-01-01

## Command

```powershell
python -m pytest -q
```

## Result

**256 passed, 1 warning, 42.19 seconds.**

`git diff --check` also passed.

The warning is the existing Starlette deprecation warning from the installed
test dependency. It does not fail the suite and was not hidden.

## Covered behaviour

- Required-field and KINGS attribution validation.
- Timestamp normalization and malformed timestamp rejection.
- Explicit `INSUFFICIENT_EVIDENCE` classification for missing provenance.
- Raw hashing and normalized storage.
- Append-only PEIR snapshot persistence.
- Idempotent duplicate handling.
- Conflicting identity rejection without overwrite.
- Bounded JSON/JSONL export parsing and source-file hashing.
- Recurring worker uses only the read-only PEIR export path.
- Deterministic export source cursors.
- Oversized export rejection.
- Missing-export fail-closed preflight.
- 30-day local evidence retention.
- Read-only KINGS SQLite ingestion and byte-preservation.
- Worker failure recording and restart-safe operation.
- Single-flight overlap protection.
- Service readiness/report behaviour.
- Existing lifecycle, replay, analytics, preflight, and proposal regressions.

## Not tested by this package

- Availability of a genuine PEIR JSON/JSONL export for runtime activation.
- Provider execution or fill reconciliation.
- Production deployment, restart, backup restoration, or host capacity.
- Any live or paper order.
