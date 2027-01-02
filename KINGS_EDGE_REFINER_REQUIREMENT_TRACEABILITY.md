# KINGS EDGE REFINER — REQUIREMENT TRACEABILITY

**Reviewed:** 2027-01-01T22:47:21+01:00  
**Scope:** KINGS-only final design  
**Status:** Design traceability complete; operational evidence gates open

| ID | Requirement | Design location | Implementation/test evidence | Current status |
|---|---|---|---|---|
| KER-01 | KINGS-only isolated scope | Final design §§1–2 | `kings/edge_contract.py`; prior Edge suite | PASS — design/tested locally |
| KER-02 | Read-only PEIR JSON/JSONL intake | §§2–3, 10 | `kings/edge_refiner.py`; `tests/test_edge_contract.py`, `test_edge_preflight.py` | PASS — design/tested locally |
| KER-03 | Provenance classification | §3 | Contract tests and prior data-quality report | PASS — design/tested; live evidence incomplete |
| KER-04 | Stable identity chain | §4 | Contract/replay tests; prior lifecycle reconciliation report | PASS — design/tested; current source not reproducible |
| KER-05 | Open vs closed outcome separation | §§4–5 | Analytics/replay tests; data-quality report | PASS — control; outcome population absent |
| KER-06 | Independent P&L/cost reconciliation | §§4–5, 7 | Requirements/acceptance criteria; no closed sample | BLOCKED — evidence gate |
| KER-07 | Five-minute bounded single-flight collection | §§2, 5, 9 | `kings/edge_worker.py`; worker tests | PASS — design/tested locally |
| KER-08 | Separate evidence volume and 30-day retention | §§2, 8–9 | Retention tests and prior resource report | PASS — design/tested locally |
| KER-09 | No PEIR/KINGS writes or order path | §§1, 8, 10 | Service/contract/security tests | PASS — design/tested locally |
| KER-10 | Strategy/config/risk changes require owner approval | §§1, 6–7 | Recommendation schema and governance reports | PASS — design control |
| KER-11 | Versioned recommendations and audit trail | §6 | Recommendation schema, reproducibility report | PASS — design/tested locally |
| KER-12 | Historical analysis without look-ahead | §§5, 7 | Replay/analytical validation reports | PASS — design/tested locally |
| KER-13 | Deterioration and drift detection | §5 | Analysis engine report; baseline not yet frozen | PARTIAL — design complete, calibration blocked |
| KER-14 | Authenticated non-secret status surface | §§8, 10–11 | `kings/edge_service.py`; service tests | PASS — prior local test evidence |
| KER-15 | Fail-closed invalid/stale/conflicting input | §§2, 4, 9, 11 | Contract/preflight/replay tests | PASS — design/tested locally |
| KER-16 | Bounded resources and retention | §9 | Resource verification and retention tests | PASS — local evidence; target operation not verified |
| KER-17 | Monitoring and recovery evidence | §11 | Runbook/resilience/resource reports | PARTIAL — target deployment not verified |
| KER-18 | PEIR formal acceptance before activation | Closure and acceptance matrix | PEIR acceptance matrix; latest PEIR reports | BLOCKED — not verified |
| KER-19 | Independent design/release review | Independent review document | PEIR owner register and Edge review report | BLOCKED — no external sign-off |
| KER-20 | Objective baseline measurement | §7 | Phase 2B gate records | BLOCKED — no verified closed-outcome sample |

## Verification evidence reused

The prior local implementation record reports `256 passed, 1 warning` for the
full KINGS Edge suite, `17 passed, 1 warning` for the targeted Edge suite,
successful synthetic preflight, and a four-check synthetic service smoke. These
are reused as prior local test/build evidence; they were not rerun in this
handoff because the current handoff prohibits runtime/container actions.

## Traceability conclusion

The control design is traceable and locally tested, but the evidence-dependent
requirements remain blocked. No requirement marked `BLOCKED` or `PARTIAL` may
be converted to operational PASS by documentation alone.

## Stage 03 correction and re-review record

The Stage 02 design review identified the need for explicit component and
failure boundaries, metric formulas/exclusions, field-status classification,
and independent version identifiers. Those sections were added to the final
design and re-read during Stage 03. The correction is `PASS — documentation
complete`; it does not change the blocked operational requirements.

