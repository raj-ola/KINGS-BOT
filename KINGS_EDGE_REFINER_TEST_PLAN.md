# KINGS Edge Refiner — Test Plan

## Required layers

1. Unit: schema, identity, timestamps, freshness, deduplication, replay,
   versions, calculations, proposal states and safe fallbacks.
2. Contract: PEIR export shape, version compatibility, bounded input, source
   cursors and authentication behavior.
3. Integration: read-only ingestion, lifecycle reconciliation, evidence
   persistence, report fingerprints and no-write boundaries.
4. Regression: all existing repository tests, with no unrelated behavior
   change.
5. Isolated smoke: dedicated image, synthetic export, authenticated health and
   report endpoints.

Tests must not use live endpoints, credentials, orders, PEIR writes or KINGS
runtime state.
