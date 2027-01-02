# KINGS Edge Refiner — Test Evidence

**Verified:** `2027-01-01T21:10:47+01:00`

| Check | Result | Evidence |
|---|---|---|
| Targeted Edge tests | PASS | `17 passed, 1 warning` |
| Full repository regression | PASS | `256 passed, 1 warning in 46.26s` |
| Preflight | PASS | Synthetic JSONL; 300s interval; 30-day retention; no-write flags |
| Dedicated image build | PASS | `kings-edge:local`, image digest `sha256:5fb9ecfacf339cddbfae72999acc15f3232867c6a91f55bd144cf1197fdeffa3` |
| Disposable image smoke | PASS | `/live`, authenticated `/ready`, `/health`, `/report` HTTP 200; 2 synthetic snapshots |
| Source mutation | NOT RUN / NOT AUTHORIZED | No PEIR/KINGS runtime or source records were mounted writable |
| Performance validation | BLOCKED | No genuine closed-outcome sample |

The initial full-suite attempt was invalid due to a locked system temp path;
the corrected repository-local temp run is the final regression result.

## Stage 06 verification — 2027-01-01T23:36:17+01:00

- Compile/import: `python -m compileall -q kings scripts` — **PASS**.
- Dependency consistency: `python -m pip check` — **PASS**, no broken
  requirements.
- Targeted Edge suite: **38 passed, 1 warning in 14.65s**.
- Full repository regression: **256 passed, 1 warning in 50.53s**.
- AST safety scan: **PASS**, no forbidden network/order/credential/PEIR-write
  imports or calls in the seven approved Edge implementation modules.
- Linter/type/dependency-audit tools: **NOT AVAILABLE** (`ruff`, `mypy`, and
  `pip-audit` were not installed).
- Defects: no Critical/High defect; one existing non-blocking Starlette/httpx
  deprecation warning, recorded in `KINGS_EDGE_REFINER_DEFECT_LOG.md`.
- Sustained CPU/RAM capacity and provider outage recovery: **NOT RUN**; these
  remain operational/deployment evidence gates.
