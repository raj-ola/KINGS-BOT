# KINGS Edge Refiner — Resource Verification Report

**Verdict:** `BOUNDED LOCAL CONTRACT VERIFIED — SUSTAINED CAPACITY NOT VERIFIED`

Verified configuration:

- Five-minute single-flight cadence.
- 60-second per-pass timeout.
- 8 MiB default PEIR export ceiling.
- 30-day local evidence/report/audit/run retention.
- Latest-only reports by default; optional history is explicit.
- Separate writable Edge data path and read-only PEIR export path.
- Dedicated image size observed at approximately 202.6 MB.

Unit and integration tests showed no resource or overlap regression. No sustained
host/container capacity test was run; production or accepted-environment
capacity remains a PEIR/owner acceptance gate.
