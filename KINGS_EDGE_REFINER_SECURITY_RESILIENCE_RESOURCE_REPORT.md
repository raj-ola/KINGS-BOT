# KINGS Edge Refiner — Stage 08 Security, Resilience and Resource Verification

**Stage:** 08 of 14  
**Verdict:** `PASS — LOCAL CONTROLS VERIFIED; DEPLOYMENT/OPERATIONAL LIMITS REMAIN OPEN`  
**Scope:** KINGS Edge Refiner only  
**Verified:** 2027-01-02T00:30:45+01:00  
**Runtime actions:** None

## Executive result

The local Edge implementation passed the focused security, read-only,
retention, failure, restart, overlap, authentication, and recovery tests. The
Edge dependency/source scan found no network client, order path, credential
reader, PEIR write path, or shell/subprocess execution in the seven approved
Edge implementation modules.

No Critical or High Edge security/resilience defect was found. The local
checked-in PEIR file is not OS read-only for the current user; the implementation
enforces read-only access at the SQLite adapter (`mode=ro` and
`PRAGMA query_only=ON`), and an accepted deployment must additionally provide a
read-only source mount. Sustained host capacity, host restart, provider outage,
and target-environment recovery remain unverified operational evidence.

## 1. Commands and results

| Check | Command/method | Result |
|---|---|---|
| Focused security/resilience suite | `python -m pytest -q --basetemp=work/pytest-stage8-security-20270101 tests/test_edge_contract.py tests/test_edge_refiner.py tests/test_edge_worker.py tests/test_edge_preflight.py tests/test_edge_service.py` | `27 passed, 1 warning in 5.55s` |
| Compile/import | Stage 06 compile result reused; no source change since that pass | PASS |
| AST safety/dependency scan | Seven approved Edge modules; forbidden imports/calls list | PASS; empty forbidden lists |
| Edge dependencies | `requirements-edge.txt` inspection | Only bounded FastAPI/Uvicorn declarations |
| Diff check | `git diff --check` | Exit `0`; existing line-ending warnings only |

The one warning is the existing Starlette/httpx TestClient deprecation warning.
It is non-blocking and remains in the defect log.

## 2. Read-only and isolation controls

### Source adapter

`KingsSQLiteReader` opens a source URI with `mode=ro`, sets
`PRAGMA query_only=ON`, verifies the pragma, and owns a separate connection.
The recurring worker consumes only a PEIR JSON/JSONL export and writes only to
the separate Edge evidence/report paths.

### Local permission evidence

The checked-in PEIR file was inspected without modification:

`C:\Users\user\Documents\PEIR LOCAL\PEIR-github-integration-20261229\data\peir.sqlite3`

The local file owner is `RAJKUTA\user`; the user has `FullControl` through the
Windows ACL. Therefore OS-level read-only permission is **NOT VERIFIED** in this
development checkout. The adapter-level read-only guard is verified by source
inspection and the `test_kings_sqlite_source_is_query_only_and_byte_unchanged`
test. A target deployment must use an actual read-only source mount and retain
that evidence.

### Source/dependency scan

Seven approved Edge modules were parsed with Python AST. The scan returned:

- forbidden network/order imports: `[]`;
- forbidden HTTP write, `urlopen`, shell, subprocess, and process calls: `[]`;
- Edge requirements: `fastapi>=0.115,<1`, `uvicorn>=0.30,<1`.

No exchange, broker, notification, credential, PEIR-write, KINGS-write, or
cross-bot capability was found in the approved Edge module set.

## 3. Secret and input controls

- Edge API tokens are read from protected environment configuration and are not
  returned in health/report payloads.
- The Edge example config has a null token and no secret value.
- The shared KINGS example environment contains unrelated secret-name
  placeholders but no values; it must not be used as an Edge deployment env
  file. This is a documentation boundary risk, not evidence of secret exposure.
- Input validation covers KINGS attribution, approved symbols/directions,
  timestamps, numeric ranges, provenance, size, malformed/empty input,
  duplicate/conflict identity, and stale/insufficient evidence.
- Audit records distinguish append, duplicate, conflict, accepted/rejected
  validation, failed runs, and proposal creation. Append-only/conflict tests
  passed.

## 4. Resilience, retention and failure containment

The focused suite passed tests covering:

- missing export and failed-run recording;
- malformed, oversized, stale, duplicate, and conflicting input;
- evidence append-only behavior and source byte preservation;
- retention pruning without touching the input source;
- atomic report replacement;
- worker restart reuse without duplicate evidence;
- single-flight overlap rejection;
- degraded readiness and authenticated report/health behavior;
- preflight separation of read-only input and writable Edge outputs.

The configured guardrails are a five-minute interval, 60-second per-pass
timeout, 8 MiB input ceiling, 30-day retention, latest-only report behavior by
default, and no queued overlapping worker pass.

Host restart, process kill, provider outage, sustained load, and target storage
failure were not exercised because they require a separately approved runtime
environment. Local failure/recovery controls are verified; operational recovery
is not claimed.

## 5. Local resource sample

A one-shot synthetic worker run was executed without starting a service or
container. It ingested two labeled synthetic records into a temporary isolated
directory:

| Measure | Result |
|---|---:|
| Worker status | `OK` |
| Records ingested | 2 |
| Wall time | 194.485 ms |
| Process CPU time | 78.125 ms |
| Peak Python heap | 52,483 bytes |
| Temporary evidence/report storage | 54,277 bytes |
| Configured interval | 300 seconds |
| Configured pass timeout | 60 seconds |
| Configured retention | 30 days |

The Windows RSS API was unavailable in the interpreter, so peak Python heap is
reported instead of full process RAM. This small synthetic run is a bounded
behavior sample and is not sustained capacity evidence or a production limit.

## 6. Monitoring and operator stop conditions

The worker health contract exposes readiness, running state, last run, run age,
failure streak, source kind, input ceiling, evidence/report paths, interval,
retention, single-flight status, and explicit no-write/no-order/no-strategy
flags. The service exposes unauthenticated liveness and authenticated readiness,
health, and report routes.

Operator stop conditions are: missing/stale/invalid export, schema drift,
source identity mismatch, evidence-store failure, report-write failure, worker
overlap, repeated failure, disk/retention pressure, missing authentication,
PEIR acceptance gap, or absent independent outcome evidence. The safe response
is degraded/not-ready state and audit evidence, not a strategy or execution
change.

## 7. Residual risk disposition

The residual risks are maintained in
`KINGS_EDGE_REFINER_RESIDUAL_RISK_REGISTER.md`. No unresolved Critical/High
Edge security or resilience defect remains. The following remain open as
deployment/governance limitations: OS read-only mount proof, sustained target
capacity, host/provider recovery, optional static-tool availability, PEIR formal
acceptance, independent review, and genuine closed-outcome evidence.

## Stage 08 conclusion

`PASS — LOCAL SECURITY, RESILIENCE, ISOLATION, AND BOUNDED-RESOURCE CONTROLS
VERIFIED.` This is not deployment, operational health, PEIR acceptance, or
performance evidence. Stage 09 independent implementation audit has not started.

