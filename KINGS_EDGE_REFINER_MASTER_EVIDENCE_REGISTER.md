# KINGS EDGE REFINER — MASTER EVIDENCE REGISTER

**Scope:** KINGS-only Edge Refiner  
**Register timestamp:** 2027-01-02T10:43:02+01:00
**Evidence rule:** Report-attested, tested, verified, simulated, and not-verified states are kept distinct.

| ID | Claim/evidence item | Source | Method / timestamp | Status |
|---|---|---|---|---|
| EV-001 | Phase 1B owner package approved | `outputs/EDGE_REFINER_PHASE1B_OWNER_DECISION.md` | Owner record dated 2027-01-01T20:00:15+01:00 | VERIFIED — owner record |
| EV-002 | Prior runtime report recorded 64 Edge snapshots and 64 unique IDs | `outputs/EDGE_REFINER_MASTER_STATUS.md`, `EDGE_REFINER_DATA_READINESS_REPORT.md` | Prior report review during closure | REPORT-ATTESTED; not reproduced now |
| EV-003 | Prior runtime report recorded 42 orders, 1 open trade, 71 lifecycle rows, and 68 notifications | Prior Phase 1B reports and status register | Prior report review during closure | REPORT-ATTESTED; not reproduced now |
| EV-004 | Checked-in PEIR database contains no current Edge rows | `PEIR LOCAL/.../data/peir.sqlite3` | SQLite `mode=ro`; six count queries at 2027-01-01T22:47:21+01:00 | VERIFIED — empty checkout; not runtime evidence |
| EV-005 | PEIR local core has tested evidence | `PEIR_STAGE_2_LOCAL_ACCEPTANCE_20261231.md` | Report review | TESTED — local only |
| EV-006 | PEIR Stage 3 later gates remain blocked | `PEIR_STAGE_3_LOCAL_ACCEPTANCE_20261231.md` | Report review | VERIFIED — acceptance still open |
| EV-007 | PEIR final security/recovery status is not ready | `PEIR_FINAL_SECURITY_AND_RECOVERY_REPORT.md` | Report review | VERIFIED — not ready |
| EV-008 | PEIR owner decisions remain open | `PEIR_STAGE_02S_OWNER_DECISION_REGISTER.md` | Report review | VERIFIED — open |
| EV-009 | KINGS Edge design/contract/runbook package exists | Existing KINGS Edge reports and source files | Read-only inventory | VERIFIED — design/package present |
| EV-010 | Prior full Edge suite passed 256 tests | `KINGS_EDGE_REFINER_TEST_EVIDENCE.md` / implementation report | Prior recorded test run | TESTED — reused, not rerun |
| EV-011 | Prior targeted Edge suite passed 17 tests | Implementation/test evidence reports | Prior recorded test run | TESTED — reused, not rerun |
| EV-012 | Prior synthetic preflight and service smoke passed | Implementation report and test evidence | Prior isolated synthetic run | SIMULATED/TESTED — not live evidence |
| EV-013 | No current approved genuine PEIR JSON/JSONL export was available at the pre-approval closure | Existing readiness/gap reports plus closure inventory | Historical read-only evidence review before owner approval | SUPERSEDED by EV-066 |
| EV-014 | No independently reconciled closed-outcome sample is available | Data-readiness, lifecycle, analytical validation reports | Read-only evidence review | NOT VERIFIED |
| EV-015 | No external third-party design/release sign-off was available at the pre-owner-approval closure | PEIR final security report and owner register | Historical read-only evidence review before EV-065 | SUPERSEDED for owner sign-off by EV-065; PEIR formal acceptance remains open |
| EV-016 | No implementation/deployment/runtime action was taken in this handoff | Current handoff restrictions and command log | Tool activity review | VERIFIED — no Docker/container/runtime action |
| EV-017 | Stage 01–03 handoffs were read and applied | `KINGS_EDGE_REFINER_ALL_STAGE_HANDOFFS.zip` entries 01–04 | `tar -xOf` read-only extraction at 2027-01-01T22:57:07+01:00 | VERIFIED |
| EV-018 | Repository state is preserved | KINGS Edge repository | `git rev-parse`, `git branch --show-current`, `git status --short`, `git log` at 2027-01-01T22:57:07+01:00 | VERIFIED — dirty worktree preserved |
| EV-019 | Checked-in PEIR source tables are empty | `PEIR LOCAL/.../data/peir.sqlite3` | SQLite `mode=ro`, `PRAGMA query_only=ON`; counts and duplicate/malformed checks at 2027-01-01T22:57:07+01:00 | VERIFIED — zero rows; runtime sample not reproduced |
| EV-020 | Exact implementation approval is absent | Phase 1B owner decision, implementation plan, readiness reports, approval search | Read-only `rg` search and direct document review at 2027-01-01T22:57:07+01:00 | VERIFIED — Stage 04 blocked |
| EV-021 | Exact approval package prepared | `KINGS_EDGE_REFINER_IMPLEMENTATION_APPROVAL_REQUEST.md` | Documentation-only creation | VERIFIED — pending owner decision |
| EV-022 | Owner approved getting through Stage 04 | Current owner instruction and approval-request addendum | Approval recorded at 2027-01-01T23:07:38+01:00; bounded to Stage 04 baseline scope | VERIFIED — Stage 04 approval |
| EV-023 | Stage 04 repository/source baseline captured | `KINGS_EDGE_REFINER_IMPLEMENTATION_BASELINE.md` | Git identity, status, source SHA-256 manifest, and pre-change test evidence | VERIFIED |
| EV-024 | Non-destructive backup exists | `outputs/stage4-baseline-20270101-230500/` | Git bundle and structured worktree ZIP; hashes recorded in baseline | VERIFIED |
| EV-025 | Stage 05 was not started at the Stage 04 snapshot | Master status and repository command log | No Stage 05 action had occurred when the Stage 04 baseline was recorded | VERIFIED — historical snapshot |
| EV-026 | Stage 05 handoff was read and applied | `KINGS_EDGE_REFINER_05_ENGINE_IMPLEMENTATION.md` and Stage 06 boundary | ZIP read with `tar -xOf`; implementation scope matched Stage 04 boundary | VERIFIED |
| EV-027 | Approved Edge implementation is present | KINGS Edge source/modules and prior implementation report | Approved-file diff review and source inventory | VERIFIED — reused; no redundant rewrite |
| EV-028 | Approved Edge modules compile | `kings/edge_contract.py`, `edge_refiner.py`, `edge_service.py`, `edge_worker.py`, preflight and runner | `python -m compileall -q` at Stage 05 review | PASS |
| EV-029 | Prohibited-access scan found no executable Edge path | Approved Edge modules/scripts/tests | `rg` scan for network writes, credentials, order path, PEIR/KINGS writes | PASS — documentation strings only |
| EV-030 | Stage 05 changelog recorded | `KINGS_EDGE_REFINER_IMPLEMENTATION_CHANGELOG.md` | Documentation update in approved repository | VERIFIED |
| EV-031 | Stage 06 handoff and Stage 07 boundary were read | `KINGS_EDGE_REFINER_06_ENGINEERING_TESTS_AND_FIXES.md`, `07_DATA_AND_ANALYTICAL_VALIDATION.md` | ZIP read with `tar -xOf` | VERIFIED |
| EV-032 | Static/compile/dependency checks passed where tools were available | Stage 06 test results | `compileall` exit 0; `pip check` no broken requirements | PASS |
| EV-033 | Targeted Edge suite passed | `KINGS_EDGE_REFINER_TEST_PLAN_AND_RESULTS.md` | Repository-local pytest run | PASS — 38 passed, 1 warning |
| EV-034 | Full regression passed | `KINGS_EDGE_REFINER_TEST_PLAN_AND_RESULTS.md` | Repository-local pytest run | PASS — 256 passed, 1 warning |
| EV-035 | Safety AST scan passed | Stage 06 test results | Seven approved Edge modules; no forbidden imports/calls | PASS |
| EV-036 | Stage 06 limitations recorded | `KINGS_EDGE_REFINER_DEFECT_LOG.md` | Warning/tool availability/resource boundary review | VERIFIED — no Critical/High defect |
| EV-037 | Stage 07 handoff and Stage 08 boundary were read | `KINGS_EDGE_REFINER_07_DATA_AND_ANALYTICAL_VALIDATION.md`, `08_SECURITY_RESILIENCE_RESOURCE_VERIFICATION.md` | ZIP read with `tar -xOf` | VERIFIED |
| EV-038 | Synthetic structural fixture is complete and attributed | `tests/fixtures/peir_edge_export.synthetic.jsonl` | JSONL parse; KINGS attribution, unique IDs, contiguous windows, zero closed trades | PASS — structural only |
| EV-039 | Checked-in PEIR source remains empty | `PEIR LOCAL/.../data/peir.sqlite3` | SQLite `mode=ro` and `PRAGMA query_only=ON` | VERIFIED — no current outcomes/linkage |
| EV-040 | Calibration formulas independently reproduced | Stage 07 validation report | Hand-calculated WIN/LOSS/BREAKEVEN oracle matched engine after corrected drawdown oracle | PASS — synthetic only |
| EV-041 | Missing realized P&L is excluded from gross-R metrics | Stage 07 validation report | Synthetic WIN without P&L returned `gross_r=None` | PASS |
| EV-042 | Strategy-performance validation remains blocked | Stage 07 validation report | No independently reconciled closed outcomes, P&L, fees, funding, or slippage | BLOCKED — correct disposition |
| EV-043 | Stage 07 validation report recorded | `KINGS_EDGE_REFINER_DATA_AND_ANALYTICAL_VALIDATION.md` | Documentation and evidence update | VERIFIED |

| EV-044 | Stage 08 and Stage 09 handoffs were read | `08_SECURITY_RESILIENCE_RESOURCE_VERIFICATION.md`, `09_INDEPENDENT_IMPLEMENTATION_AUDIT.md` | ZIP read with `tar -xOf` | VERIFIED |
| EV-045 | Focused Stage 08 security/resilience suite passed | `KINGS_EDGE_REFINER_SECURITY_RESILIENCE_RESOURCE_REPORT.md` | Repository-local pytest run | PASS — 27 passed, 1 warning |
| EV-046 | Stage 08 source/dependency safety scan passed | `KINGS_EDGE_REFINER_SECURITY_RESILIENCE_RESOURCE_REPORT.md` | AST scan across seven approved Edge modules; no forbidden imports/calls | PASS |
| EV-047 | Adapter read-only controls passed; OS read-only is not proven in dev checkout | `KINGS_EDGE_REFINER_SECURITY_RESILIENCE_RESOURCE_REPORT.md` | SQLite `mode=ro`, `PRAGMA query_only=ON`, byte-preservation test, and Windows ACL inspection | PASS with deployment control open |
| EV-048 | One-shot synthetic resource sample recorded | `KINGS_EDGE_REFINER_SECURITY_RESILIENCE_RESOURCE_REPORT.md` | Local worker run: 194.485 ms wall, 78.125 ms CPU, 52,483-byte peak Python heap, 54,277-byte temporary storage | TESTED — not sustained capacity evidence |
| EV-049 | Stage 08 security/resilience/resource report recorded | `KINGS_EDGE_REFINER_SECURITY_RESILIENCE_RESOURCE_REPORT.md` | Documentation and evidence update | VERIFIED |
| EV-050 | Threat model and residual-risk register updated | `KINGS_EDGE_REFINER_THREAT_MODEL.md`, `KINGS_EDGE_REFINER_RESIDUAL_RISK_REGISTER.md` | Stage 08 appendix and nine residual-risk entries | VERIFIED |
| EV-051 | Stage 09 independent implementation audit completed | `KINGS_EDGE_REFINER_INDEPENDENT_IMPLEMENTATION_AUDIT.md` | Separate reviewer inspected actual source, tests, configuration, and evidence | VERIFIED — no unresolved local Critical/High finding |
| EV-052 | Stage 09 High/Medium findings corrected | KINGS Edge source, tests, requirements, and `Dockerfile.edge` | Contract fail-closed validation, invalid-export failure, cohort separation, cooperative cancellation, and direct pinning patches | VERIFIED |
| EV-053 | Corrected focused Edge suite passed | `KINGS_EDGE_REFINER_INDEPENDENT_IMPLEMENTATION_AUDIT.md` | Repository-local pytest run | PASS — 33 passed, 1 warning |
| EV-054 | Corrected full repository regression passed | `KINGS_EDGE_REFINER_INDEPENDENT_IMPLEMENTATION_AUDIT.md` | Repository-local pytest run | PASS — 262 passed, 1 warning |
| EV-055 | Direct runtime dependency and platform-specific base-image pins recorded | `requirements-edge.txt`, `Dockerfile.edge` | Exact FastAPI/Uvicorn pins; Linux/amd64 base digest `sha256:c0f2c86bffc717a7b42cb53ff6022ff5f51f25f355ef496fca4b06b316e78fcd` | VERIFIED |
| EV-056 | Independent re-review found no remaining local Critical/High finding | Stage 09 reviewer result | Safe focused retest reported 44 passed, 1 warning; no files modified | VERIFIED |
| EV-057 | Consolidated Stage 01–09 limit audit recorded | `KINGS_EDGE_REFINER_STAGES_01_09_LIMIT_AUDIT.md` | Stage-by-stage status, limits, resolutions, and open external gates | VERIFIED |
| EV-058 | Complete Linux/amd64 transitive dependency lock validated | `requirements-edge.lock` | pip dry-run with `--require-hashes`, Python 3.12, Linux amd64 target; exit `0` | PASS |
| EV-059 | Locked local image rebuilt and inspected | `Dockerfile.edge`, local Docker image `kings-edge:stage9-locked` | Docker build completed; image manifest digest `sha256:0c51d0e41e013e01d00ea3e4e411f9231358e18ec4b7d20af9165dcc18558ffb`; no container/service start | VERIFIED — local artifact only |
| EV-060 | Fresh PEIR acceptance and source-evidence recheck remains open | PEIR final security/recovery, full-system audit, local acceptance reports, and checked-in SQLite | Read-only review; formal acceptance remains open/not ready and relevant checked-in tables remain empty | VERIFIED — external gates remain open |
| EV-061 | Final Stage 09 integrity verification passed | KINGS Edge worktree | Full repository pytest `262 passed, 1 warning in 53.23s`; compileall exit `0`; pip check clean; lock validation exit `0`; `git diff --check` exit `0`; image inspect confirms Linux/amd64 manifest | VERIFIED |
| EV-062 | Live PEIR volume contains genuine KINGS source records | Running `peir:dev` volume and local HTTP endpoints | Read-only SQLite query at 2027-01-02T01:31:28+01:00: 71 Edge snapshots, 45 execution orders, 19 closed execution fragments; `/live` 200, `/health` 503, `/ready` 503 | VERIFIED — source presence only; acceptance and reconciliation remain open |
| EV-063 | Live closed-outcome reconciliation attempted | Running PEIR SQLite ledger and health payload | 19 closed KINGS execution rows; 12 provider P&L values; 7 null; duplicated provider-position fragments; 6 unmatched orders and 27 unmatched fills | BLOCKED — incomplete independent reconciliation |
| EV-064 | PEIR GitHub acceptance evidence independently rechecked | `raj-ola/PEIR` branch `codex/peir-multi-provider-core-20261229` | Final security report still says no independent reviewer sign-off and `NOT READY for final acceptance`; Stage 2 acceptance still says operational acceptance open | VERIFIED — external acceptance remains open |
| EV-065 | Owner independent-review acceptance recorded | `PEIR_INDEPENDENT_REVIEWER_OWNER_ACCEPTANCE_20270102.md` | Owner explicitly signed, approved, and accepted PEIR as independent reviewer; acceptance is conditional on current safety evidence | VERIFIED — owner sign-off recorded |
| EV-066 | Hashed owner-approved KINGS PEIR JSONL export created | `KINGS_PEIR_EDGE_EXPORT_20270102.jsonl`, manifest | 71 source-preserving rows; SHA-256 `B9EB78DFABA9309F297501DE284D25B8B3EAF5C9FD51F01DF7539C0064570AAA`; Edge preflight PASS; one-shot runner accepted 71/71 | VERIFIED — export gate closed for isolated validation |
| EV-067 | Isolated Edge target verification passed | Disposable `kings-edge:stage9-locked` container, separate volume `kings-edge-verify-20270102c` | Read-only root, `network=none`, PEIR bind `RW=false`, authenticated `/ready` and `/health` 200, 71/71 ingested, no recommendation | PASS — isolated target only |
| EV-068 | Bounded repeated-run/resource check passed | Isolated Edge target | 10/10 passes succeeded, 71 records each, 35.86s total, 2.25–5.31s per run; sample 3.28% CPU, 35.62 MiB, 3 PIDs | PASS — bounded local capacity evidence |
| EV-069 | Restart recovery passed | Same isolated Edge evidence volume | Container recreated; readiness 200; 71 duplicate snapshots handled without failure; consecutive failures 0 | PASS — isolated recovery |
| EV-070 | Edge evidence backup/restore passed | `stage10-edge-backup-20270102/kings-edge-evidence.tar.gz`, restore volume | Backup SHA-256 `0D1FC876B55FA2534875D7192B11AE82C2AA1AEE0E7EC337422641A6B27B0D80`; restored SQLite integrity `ok`, 12 runs, 71 snapshots | PASS — isolated backup/restore |
| EV-071 | Provider outcome reconciliation remained blocked before direct provider capture | `KINGS_PROVIDER_OUTCOME_RECONCILIATION_REPORT_20270102.md` | Earlier read-only PEIR query; duplicate position identities and incomplete provider linkage | SUPERSEDED by EV-072/EV-073 |
| EV-072 | Genuine BloFin Demo provider position history captured read-only | `KINGS_BLOFIN_DEMO_POSITION_HISTORY_20270102.jsonl` | 13 closed KINGS positions from authenticated provider UI; JSONL PASS; SHA-256 `42ECB83D8368E59836350C8E36291F19C49E34C86F50D15C7A6B383F94B73633` at 2027-01-02T09:14:02+01:00 | VERIFIED — provider source capture; UI does not expose stable position IDs |
| EV-073 | Provider-to-PEIR reconciliation attempted against current live ledger | `KINGS_PROVIDER_OUTCOME_RECONCILIATION_REPORT_20270102.md`, live PEIR volume | 13 provider closed positions / 39 provider trading-history rows; 21 PEIR closed fragments; quantity scale mismatch, duplicate identities, and incomplete joins | BLOCKED — exact mapping and PEIR safety resolution required |
| EV-074 | PEIR BloFin contract/netting source audit and focused regression verification | PEIR `blofin_execution.py`, `execution_runtime.py`, public instrument metadata, `tests/test_blofin_execution.py`, `tests/test_execution_runtime.py` | NEAR contract value `10`, AAVE contract value `0.1`; existing adapter math uses contract value; focused suite `54 passed` | VERIFIED — fail-closed controls pass; live netting attribution remains blocked |
| EV-075 | PEIR net-position residual recurrence control and committed artifact verified | `PEIR_NETTING_FIX_ARTIFACT_VERIFICATION_20270102.md`, PEIR source checkout, focused tests, committed image `peir:release-20270102` | Focused suite `55 passed in 36.50s`; committed source/image SHA-256 `9DD19B5E88B23701D207DA0C987B4203B7EB63F0C4EB9B9AF3160E1B27FA9DB6`; image manifest `sha256:7aff1927c2bc0997db197ab69753f41bb4aef586244705ec228f3ebb0c8f3045`; network-disabled inspection and compile passed | VERIFIED — committed source/artifact recurrence control |
| EV-076 | Approved local PEIR runtime replacement verified | Running `peir` container and committed image `peir:release-20270102` | Container image ID `sha256:7aff1927c2bc0997db197ab69753f41bb4aef586244705ec228f3ebb0c8f3045`; embedded source hash matches committed source; `/live`, `/ready`, `/health` all 200; KINGS residual row `OPEN` with lookup `VERIFIED`; no dependency restart | PASS — local PEIR runtime only |
| EV-077 | Full system regression sweep passed | KINGS Edge and PEIR repositories | KINGS `262 passed, 1 warning`; PEIR `339 passed, 1 skipped`; KINGS preflight against genuine 71-row export PASS; compileall/pip check/diff check PASS | VERIFIED — local test evidence |
| EV-078 | Full local recovery backup created and hashed | `C:\Users\user\Documents\Codex\_backups\KINGS_EDGE_PEIR_FULL_20270102_1015`, secondary preserved copy | 1,736 hashed source/evidence files; PEIR volume archive SHA-256 `3ED873BA345E939D69D6941CBFE8F7C2DA576F2ED39E861F34C4BE03CD5E56A1`; final image archive SHA-256 `D2F35E865C9E7FD8C3FDDA9625F66A2428B8551331F15A68DEABDA79A18C3968`; portable archives exclude secrets | PASS — local backup; off-device copy still required |
| EV-079 | Fresh KINGS Edge artifact rebuilt and verified | `Dockerfile`, local image `kings-edge:full-audit-20270102` | Docker build PASS; manifest `sha256:1793a951cacfbf35c6609bb60b186542ef73d8d257ee2b40976f96d08c49d67`; no Edge container started | PASS — local artifact only |

## Register controls

- A report-attested count is not a source-record verification.
- A local test is not a deployment or live-health claim.
- A synthetic export is not a genuine PEIR export.
- An open trade is not a closed outcome.
- A design review in this register is not an independent external sign-off.

## Current evidence verdict

The design package, owner acceptance record, hashed export, isolated Edge
target verification, genuine provider-source capture, PEIR source/artifact
recurrence control, approved runtime replacement, full test sweep, and local
backup are complete. The operational evidence chain remains incomplete because
historical provider outcomes cannot be joined one-to-one to PEIR fragments,
formal PEIR acceptance is not verified, and Edge has not been activated. The
master status remains
`PARTIAL — HISTORICAL PROVIDER RECONCILIATION AND EDGE ACTIVATION OPEN`.

The 14-stage execution position is `STAGE 10 BOUNDED ISOLATED VERIFICATION COMPLETE`.
The isolated export, target, restart, backup/restore, provider-source capture,
source/artifact recurrence-control, PEIR runtime replacement/readiness, full
test, and local backup sub-gates are closed. Formal acceptance, exact provider
outcome reconciliation, Edge activation, sustained target capacity, and Phase
2B baseline measurement remain open.

## Final bounded-runtime evidence addendum — 2027-01-02T11:25+01:00

| ID | Claim/evidence item | Source | Method / timestamp | Status |
|---|---|---|---|---|
| EV-080 | Final PEIR source and remote parity | PEIR checkout and `origin/codex/peir-multi-provider-core-20261229` | `git rev-parse` and `git ls-remote`; both resolve to `57dd061d88af7c6188100a04035a9256a253050f` | VERIFIED |
| EV-081 | Final PEIR image/source parity | Running `peir` container and PEIR checkout | Image ID `sha256:e67ced823f2afe206a8628e2acafe8f035f01fff39ea211ba96dd90d4525e3b4`; deterministic source-tree hash `5e0bb7b0f3348e08c1158e3f79da14cd925c3c279d791fcbd826bb100b55c965` matched host/container | PASS |
| EV-082 | Final PEIR readiness | `peir:dev` local container | `/live`, `/ready`, `/health` HTTP 200; Docker health `healthy`; provider sync `HEALTHY` | PASS — local runtime |
| EV-083 | Provider attribution recurrence controls | PEIR BloFin adapter, runtime, ledger, dashboard, and regression tests | Exact client-order matching, quantity bounds, durable accounting, paginated-history backfill, and activation evidence; PEIR full suite `343 passed, 1 skipped` | VERIFIED |
| EV-084 | Current KINGS outcome state | PEIR volume read-only query | 45 KINGS execution rows; 21 closed; 14 provider P&L; 7 null; provider sync 0 unmatched orders/actions and 0 external-unowned activity | VERIFIED — exact one-to-one reconciliation still blocked |
| EV-085 | KINGS and PEIR process sweep | Docker runtime | One init plus one application process per container; KINGS healthy and not restarted; no Edge container | PASS |
| EV-086 | Final local backup set | `C:\Users\user\Documents\Codex\_backups\KINGS_EDGE_PEIR_FULL_20270102_1125` and preserved copy | 381 hashed portable files, PEIR volume/image archives, KINGS runtime data; secrets excluded | PASS — local only |
| EV-087 | Final release verdict | Master status and full-system audit | PEIR local safety readiness PASS; KINGS Edge artifact PASS/not activated; full Edge operational readiness NOT READY | VERIFIED |
| EV-088 | Final PEIR backup restore drill | `peir-data-volume-final3.tar.gz` and temporary restore volume `peir-data-restore-check-20270102-1125b` | Archive extracted; SQLite `PRAGMA integrity_check` returned `ok`; temporary volume removed after check | PASS — local restore |

The final evidence verdict is unchanged at the operational boundary: local
PEIR service readiness and recurrence prevention are verified, but formal PEIR
acceptance, exact fragment-level provider reconciliation, Edge activation, a
frozen Phase 2B baseline, and off-device backup/restore evidence remain open.

## Current release verification — 2027-01-02T14:31+01:00

| ID | Claim/evidence item | Source | Method / result | Status |
|---|---|---|---|---|
| EV-089 | Latest PEIR clean source tested | PEIR commit `0297ecf86e40993767b96992525ff59bb5bf6ac8` | Clean archive test run: `347 passed, 1 skipped` | VERIFIED |
| EV-090 | Latest PEIR image rebuilt from clean pushed source | `peir:dev` local container | Clean build manifest `sha256:06e3571cd797bdf8498081445f01f5cb21c5531aa06920fb2c6a744c961bcc7d`; running image ID `sha256:6a7b27b6f18bce70a27f01a587040fdd207af17d54b229730b3e7b1ddf4c8b56`; data volume preserved | VERIFIED |
| EV-091 | PEIR safety guardrail after current sync | PEIR `/live`, `/ready`, `/health`; read-only ledger query | `/live=200`; `/ready=503`; `/health=503`; `execution.provider_position_safety_failure`; one `AMBIGUOUS_AGGREGATE_CLOSE`; one unmatched current provider position | VERIFIED — correctly fail-closed |
| EV-092 | Canonical provider position export created | `KINGS_PROVIDER_POSITION_OUTCOMES_20270102.jsonl` and manifest | 15 stable position-history rows; JSONL PASS; SHA-256 `D08B8B05C640AC5048B131CD5009FF1F9EF77C370A80445942B1AFF926E9030B` | VERIFIED — position-level only |
| EV-093 | Current fragment ambiguity quantified | PEIR read-only query | 23 closed fragments; 15 row P&L; 8 null; 15 provider positions; 7 shared provider identities; provider fill ledger `0` rows | VERIFIED — exact fragment P&L still blocked |
| EV-094 | Phase 2B evidence lock recorded | `KINGS_EDGE_PHASE2B_BASELINE_LOCK_20270102.md` | Exact period, dataset hash, cost limitations, and minimum-sample failure recorded as `FROZEN_INSUFFICIENT_SAMPLE — AUDIT HOLD ONLY` | VERIFIED — not an operational baseline |
| EV-095 | Current PEIR acceptance scope updated | `PEIR_CURRENT_LOCAL_ACCEPTANCE_ADDENDUM_20270102.md` | Owner acceptance covers clean artifact and bounded advisory use; current runtime readiness failure and non-third-party sign-off are explicitly not waived | VERIFIED — scoped only |
| EV-096 | Edge runtime safety rechecked | Running `kings-edge` service | Authenticated `/ready=200`, `/health=200`; interval `300s`; retention `30d`; single-flight; read-only PEIR mount; separate evidence volume; no orders/PEIR writes/strategy changes | PASS — bounded local activation |
| EV-097 | Encrypted off-device backup availability checked | Host filesystem inventory | Only local `C:` filesystem is available; no removable/off-device destination or approved protected passphrase was supplied | OPEN — external target required |

### Current evidence verdict

The new PEIR release, recurrence controls, canonical provider export, bounded
Edge runtime, and audit-only baseline lock are complete. Full operational
readiness is still not established. The fail-closed PEIR safety failure,
fragment-level ambiguity, insufficient sample, lack of independently named
external sign-off, and lack of an encrypted off-device target remain genuine
gates. No evidence was manufactured and no PEIR or trading record was edited.

| EV-098 | Fresh recovery snapshot captured after final source-image correction | `C:\Users\user\Documents\Codex\_backups\KINGS_EDGE_PEIR_CURRENT_20270102_1435` | KINGS Git bundle/archive, PEIR `0297` bundle/archive, and verified PEIR/Edge image archives were created; hashes and credential-exclusion notes are in `BACKUP_MANIFEST.md` | PASS — local only; encrypted off-device transfer remains open |
| EV-099 | Current readiness failure root cause narrowed | PEIR read-only `provider_order_history` and `execution_orders` query | Provider position `1000001313178` has `PEIR_ENTRY` owner signal `kings:27:g1:r1`, but no matching PEIR execution row; `/ready` correctly remains `503` | OPEN — normal ledger ingestion evidence required |

| EV-100 | PEIR orphan-entry recovery implemented and regression-tested | PEIR commits `b38058f` and `9145200`, `peir/blofin_execution.py`, `tests/test_blofin_execution.py` | Fail-closed/idempotent recovery requires durable `PEIR_ENTRY`, exact signal/provider identity, stable IDs, exact contract-value notional, and never copies provider P&L; PEIR suite `350 passed, 1 skipped` | VERIFIED — source and test gate |
| EV-101 | Rebuilt PEIR artifact and bounded local replacement verified | PEIR image `peir:verified-9145200`, existing `peir-data` volume | Image manifest `sha256:03f05e21782e83e5e7e70f7dfe219c886e9d615cd347e036715655d080afc1b4`; `/live=200`, `/ready=200`, `/health=200`; Docker health `healthy`; restart `0` | PASS — local runtime only |
| EV-102 | Missing KINGS execution row resolved through normal history ingestion | PEIR live volume, signal `kings:27:g1:r1` | Recovered provider order `1000149845582`; row is `FILLED/OPEN`; provider position `BLOFIN:DEMO:NEAR-USDT:1000001313178`; deterministic SL/TP clients present; no manual DB patch | VERIFIED — runtime safety blocker closed |
| EV-103 | Current exact-fragment reconciliation re-audited after recovery | PEIR live volume and provider sync result | `23` closed KINGS fragments; `17` provider P&L, `6` null; `15` provider position outcomes; `42` stable provider fills; `15` exit fills mapped; aggregate order `1000149802304` and fill `1000143450686` remain unallocated across two PEIR candidates | BLOCKED — allocation evidence still required |
| EV-104 | Edge runtime and repository re-verified | KINGS Edge branch `codex/independent-edge-refinement`, `kings-edge:verified-20270102` | Branch matches origin at `6cd190f`; full KINGS suite `262 passed, 1 warning` with writable audit temp; container healthy, restart `0`, `network=none`, PEIR mount `RW=false`, separate evidence volume | PASS — bounded advisory runtime |
| EV-105 | External evidence gates re-confirmed | Current host/runtime inventory and owner acceptance records | No separately named external independent sign-off; only local `C:` backup storage and no approved protected passphrase/destination; Edge sample remains `15/30` | OPEN — cannot be manufactured locally |
| EV-106 | Current local recovery snapshot refreshed | `C:\Users\user\Documents\Codex\_backups\KINGS_EDGE_PEIR_CURRENT_20270102_1653\BACKUP_MANIFEST.md` | Current KINGS/PEIR Git bundles and archives, verified image tar, `peir-data`, `kings-edge-data`, and `kings-edge-export` volume archives; all SHA-256 hashes recorded; credentials excluded | PASS — same-host local only; encrypted off-device copy remains open |

| EV-107 | Provider positions-history page-size defect corrected | PEIR commit `3591b4e`, `peir/blofin_execution.py`, BloFin positions-history contract, focused regression suite | Read-only positions-history requests now pass the bounded `limit=100`; focused PEIR suite `34 passed, 1 warning`; full suite `352 passed, 1 skipped, 1 warning` | VERIFIED — future ingestion coverage control |
| EV-108 | Final PEIR artifact and runtime reverified | PEIR checkout, `peir:verified-3591b4e`, local `peir` container | Source pushed; image manifest `sha256:f18fb661d7ee9c2ae342b89840d81374858b76613fb80844a5c8845ef2d920b8`; `/live=200`, `/ready=200`, `/health=200`; Docker healthy; restart `0` | PASS — local runtime only |
| EV-109 | Final provider reconciliation state captured after page-size correction | PEIR `peir.sqlite3` read-only query and latest sync record | `24` closed KINGS fragments; `22` provider P&L and `2` null; `16` provider position rows, `15` eligible verified outcomes; one aggregate close remains ambiguous across two signals; stable fills `43`, mapped exit fills `16` | BLOCKED — genuine allocation and sample gates remain |
| EV-110 | Final local repository and artifact state | KINGS Edge checkout, PEIR checkout, Docker inventory | KINGS `cdab5f6` matches origin; PEIR `3591b4e` pushed and clean; KINGS Edge `kings-edge:verified-20270102` healthy with `network=none`, read-only PEIR mount, separate evidence volume | VERIFIED — no dirty worktree or zombie container observed |
| EV-111 | External-gate sweep | Owner acceptance record, reviewer records, host storage inventory | Owner acceptance exists; no separately named external independent sign-off; only local `C:` storage; no approved protected passphrase/destination | OPEN — cannot be manufactured in the local workspace |

