# KINGS Edge Refiner — Regression Report

**Result:** `PASS WITH ONE NON-BLOCKING WARNING`

The final suite ran from the KINGS Edge repository with an explicit disposable
pytest base directory. It completed with `256 passed` and one existing
Starlette/httpx deprecation warning. No test was skipped in the final run.

The targeted Edge subset completed with `17 passed` and the same warning.
No unrelated KINGS behavior was changed by the Edge-only auth/image fixes.
