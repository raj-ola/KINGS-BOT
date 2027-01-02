# KINGS Edge Refiner — Stage 09 Independent Implementation Audit

**Stage:** 09 of 14  
**Scope:** KINGS Edge Refiner only  
**Review mode:** Independent read-only subagent review plus local retest  
**Reviewed:** 2027-01-02  
**Verdict:** `PASS — NO UNRESOLVED LOCAL CRITICAL/HIGH FINDINGS; ACTIVATION NOT READY`

## Reviewer and independence

The actual implementation, tests, configuration, and evidence were inspected by
a separate Codex review agent (`Mill`) that did not author or modify the files.
The reviewer was instructed to use read-only inspection only. This is an
independent implementation review of the KINGS Edge package; it is not PEIR
owner acceptance, an external human sign-off, or operational deployment proof.

## Commands and actual results

| Check | Command or method | Result |
|---|---|---|
| Focused Edge regression | `python -m pytest -q --basetemp=work/pytest-stage9-final-focused-20270102 tests/test_edge_contract.py tests/test_edge_refiner.py tests/test_edge_worker.py tests/test_edge_preflight.py tests/test_edge_service.py` | `33 passed, 1 warning in 7.08s` |
| Full repository regression | `python -m pytest -q --basetemp=work/pytest-stage9-final-full-20270102` | `262 passed, 1 warning in 74.63s` |
| Compile check | `python -m compileall -q` over the seven approved Edge modules/scripts | PASS |
| Dependency consistency | `python -m pip check` | `No broken requirements found` |
| Diff integrity | `git diff --check` | Exit `0`; existing LF/CRLF warnings only |
| Synthetic preflight | `python scripts/edge_preflight.py` against the checked-in synthetic JSONL fixture and temporary output paths | Exit `0`, `status=PASS` |
| Synthetic one-shot run | `python scripts/run_edge_refiner.py` against the same fixture and temporary output paths | Exit `0`, `ACCEPTED=2`, `RECORDS=2`, no proposal |
| Dependency lock and artifact | `requirements-edge.lock`, `Dockerfile.edge`, local Docker build | Full Linux/amd64 transitive hash lock validated with pip `--require-hashes`; base pinned to `python:3.12.16-slim-trixie@sha256:c0f2c86bffc717a7b42cb53ff6022ff5f51f25f355ef496fca4b06b316e78fcd`; local `kings-edge:stage9-locked` build produced manifest `sha256:0c51d0e41e013e01d00ea3e4e411f9231358e18ec4b7d20af9165dcc18558ffb`; no container or service start |
| Independent reviewer retest | Separate reviewer inspected the corrected tree and reran safe focused checks | `44 passed, 1 warning`; no files modified |

The warning in all pytest runs is the existing Starlette/httpx TestClient
deprecation warning. It is non-blocking and remains recorded as residual risk.

## Findings and dispositions

| ID | Severity | Finding | Correction | Retest/disposition |
|---|---|---|---|---|
| S9-H01 | High | Unsupported contract versions and non-KINGS instrument/direction scopes were accepted by the PEIR snapshot contract. | Require `edge-performance.v1`; reject unsupported versions and scopes outside NEARUSDT/AAVEUSDT and LONG/SHORT. | **FIXED**; negative probes and regression tests pass. |
| S9-H02 | High | An export containing only invalid snapshots could return `OK` and make readiness healthy. | Reject/conflict counts now fail closed; the worker records `FAILED`, publishes no successful report, and remains not ready. | **FIXED**; invalid-export regression and direct reviewer probe pass. |
| S9-M01 | Medium | Metrics mixed `PAPER_OUTCOME` and `CONFIRMED_OUTCOME` cohorts. | Metric grouping now includes `execution_class`. | **FIXED**; cohort-separation test passes. |
| S9-M02 | Medium | `asyncio.wait_for()` could time out the await while the worker thread continued without cancellation state. | Added cooperative cancellation checkpoints, immediate timeout degradation, shielded task handling, bounded grace, and shutdown cleanup. | **FIXED for cooperative cancellation**; runtime timeout path not exercised because service start remains prohibited. |
| S9-M03 | Medium | Direct dependencies and Docker base image were range/tag based and not reproducible from source. | Pinned direct dependencies, added `requirements-edge.lock` with hashes for the resolved Linux/amd64 runtime, pinned the platform-specific Python 3.12 slim base digest, validated the lock with pip `--require-hashes`, and rebuilt the local image. | **FIXED for the approved Linux/amd64 artifact**; target deployment and any other architecture still require separate release evidence. |

## Conformance review

- KINGS-only source attribution and approved instrument/direction scope are
  enforced at the contract boundary.
- PEIR JSON/JSONL input remains read-only and bounded; Edge writes only to its
  separate evidence/report paths.
- No exchange, broker, live endpoint, credential, order, PEIR-write, KINGS-write,
  strategy, risk, execution, or cross-bot path was found in the approved Edge
  runtime modules.
- Recommendations remain versioned, advisory, and `PENDING_HUMAN`; no automatic
  promotion path exists.
- Report and evidence identity/fingerprint handling, duplicate/conflict audit,
  retention, single-flight behavior, authentication, and degraded readiness are
  covered by the local test package.

## Remaining limitations and approval state

The following are not local implementation defects and cannot be closed by this
Stage 9 code audit:

1. PEIR formal operational acceptance and PEIR independent sign-off remain open.
2. No genuine approved PEIR JSON/JSONL export is available for source-record
   reproduction; the checked-in PEIR database remains empty in read-only queries.
3. No independently reconciled closed outcome, realized P&L, fees, funding, and
   slippage sample is available; performance calibration remains blocked.
4. OS-level read-only mount evidence, sustained capacity/RSS, host/provider
   recovery, target storage failure, and backup/restore evidence remain open.
5. Cooperative cancellation cannot forcibly interrupt a genuinely blocked
   filesystem or SQLite operation; the service timeout path was not run.
6. The Linux/amd64 transitive dependency lock and local rebuilt artifact are
   verified. A different target architecture would require its own lock and
   rebuilt-artifact verification; no target deployment was performed.
7. The worktree remains dirty with pre-existing/uncommitted Edge changes and is
   not deployed or activated.

No remaining local Critical or High implementation finding was identified after
the corrections. This audit does not authorize deployment, service start,
Docker/container start, runtime activation, baseline measurement, trading,
automatic recommendations, or changes to PEIR or KINGS.

## Current gate

Stage 09 is complete. The next sequence stage is Stage 10 operational readiness,
which remains gated by the separate PEIR acceptance, evidence, owner, and
runtime-boundary decisions recorded in the master status.
