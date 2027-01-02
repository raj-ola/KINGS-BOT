# KINGS Edge Refiner — Reproducibility Report

**Status:** `PIPELINE REPRODUCIBILITY VERIFIED IN ISOLATED TESTS`

- Input records are raw-hashed before normalization.
- Source cursors are deterministic for JSONL/list order.
- Dataset hashes and report evidence fingerprints are persisted in reports.
- Reports are written atomically to latest-only JSON/Markdown paths.
- Replay validation enforces chronological, non-overlapping windows and rejects
  post-entry leakage in qualification inputs.
- Synthetic fixture smoke output is reproducible but not performance evidence.

Reproducibility of a future performance result additionally depends on the
exact genuine PEIR export, accepted release/configuration hashes, calculation
version and independently reconciled outcome records being retained together.
