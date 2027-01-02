# KINGS Edge Refiner — Ingestion Report

**Status:** `PIPELINE VERIFIED IN ISOLATED TESTS`  
**Source:** owner-approved PEIR JSON/JSONL export contract only  

## Behavior

- Accepts one bounded JSON object, list, snapshot collection or JSONL stream.
- Enforces the configured byte ceiling before parsing.
- Validates required fields, KINGS attribution, timestamps, counts and
  provenance.
- Persists raw hashes, normalized records, source cursors and validation detail.
- Treats identical repeats as `DUPLICATE` and identity reuse with changed data
  as `CONFLICT`; neither overwrites first-seen evidence.
- Fails closed for missing, empty, oversized, malformed or non-object input.
- Performs no network access and no source mutation.

## Evidence

Covered by contract tests, worker tests, preflight tests and the disposable
container smoke. The smoke ingested two synthetic records and produced a
readiness/report response without any external connection.

## Not verified

No genuine current PEIR export was available in the authorized workspace.
Provider outcome reconciliation and live/source freshness remain separate
acceptance gates.
