# KINGS EDGE REFINER — IMPLEMENTATION PLAN

**Status:** Plan complete; implementation activation blocked by PEIR acceptance evidence  
**Scope:** One dedicated KINGS Edge Refiner Engine  
**Execution mode:** Documentation/readiness only under this work package

## 1. Sequencing and gates

| Stage | Work | Entry gate | Exit evidence | Current state |
|---|---|---|---|---|
| 0 | PEIR acceptance closure | Current PEIR evidence reviewed | Formal acceptance, independent sign-off, release/rollback package | **BLOCKED** |
| 1 | KINGS contract freeze | Design and owner scope approved | Versioned export/data/API contracts and hashes | **DESIGNED** |
| 2 | Static/pipeline verification | Stage 1 complete; genuine export available | Contract, replay, freshness, retention, no-write tests | **PREPARED; EXPORT ABSENT** |
| 3 | Local isolated validation | PEIR acceptance and owner implementation approval | Preflight PASS, isolated evidence volume, deterministic reports, resource checks | **NOT AUTHORIZED HERE** |
| 4 | Pilot readiness review | Stage 3 evidence complete | Owner approval of KINGS pilot activation and baseline | **BLOCKED** |
| 5 | Baseline measurement | Pilot activation approved; frozen valid outcomes available | Reproducible baseline and independent reconciliation | **BLOCKED — NO CLOSED SAMPLE** |
| 6 | Diagnostics/recommendations | Baseline approved | Versioned advisory findings/proposals | **NOT STARTED** |
| 7 | Controlled validation | Recommendation approval for validation | Out-of-sample result and rollback classification | **NOT STARTED** |

Existing local Phase 2A operating-mode code artifacts are preserved in the
isolated KINGS Edge repository. They were not changed, deployed, or activated
by this documentation package and do not bypass Stage 0 or Stage 3.

## 2. Stage 0 — PEIR acceptance closure

Required actions belong to the PEIR owner/reviewer, not Edge Refiner:

1. Name the acceptance authority and accepted scope.
2. Close or explicitly disposition the Stage 02S owner decision register.
3. Produce the accepted clean release, configuration/artifact hashes, backup,
   rollback manifest, and accepted local runtime evidence.
4. Close provider-boundary threshold/restart/partial-fill/recovery evidence.
5. Close MFA/security-review, retention/export, and sustained-throughput gates.
6. Obtain independent reviewer sign-off.
7. Issue the formal dated PEIR acceptance decision.

No PEIR repair, restart, deployment, or configuration change is part of this
plan.

## 3. Stage 1 — KINGS contract freeze

Freeze the documents produced in this package as the design baseline. Record:

- KINGS-only scope and approved symbols;
- PEIR JSON/JSONL export version and size limit;
- snapshot/event identity rules;
- timestamp/freshness/ordering policy;
- provenance states and missingness policy;
- 300-second single-flight operating mode, if still approved;
- 30-day local retention;
- report, proposal, approval, disablement, and rollback contracts.

Any contract change requires a new version, compatibility note, tests, and owner
review. Do not silently modify a settled interface.

## 4. Stage 2 — static and pipeline verification

Use synthetic/replay fixtures only for structural tests. Required tests:

- valid/invalid/empty/oversized JSON and JSONL;
- KINGS attribution and symbol/direction validation;
- timezone and period ordering;
- duplicate/conflict/replay and out-of-order handling;
- missing/stale/malformed provenance;
- export hash and deterministic report hash;
- read-only source and no-write negative tests;
- single-flight overlap, timeout, and bounded retry behavior;
- 30-day retention and evidence-store recovery;
- no credentials, order client, strategy writer, PEIR client, or automatic
  promotion path.

This stage may be run without a real outcome sample, but its reports must say
`pipeline validation`, not `performance validation`.

## 5. Stage 3 — local isolated validation

Only after the required gates are closed and explicitly approved:

1. Build from a clean reviewed Edge revision.
2. Run static/security/preflight checks as the same service identity.
3. Mount the PEIR export read-only and the Edge evidence volume writable only
   by the Edge service.
4. Verify no secrets, KINGS write mounts, PEIR write client, order path, or
   cross-bot path is present.
5. Run one bounded collection pass and inspect `/live`, `/ready`, `/health`,
   `/report`, evidence rows, audit rows, and source immutability.
6. Verify restart/disablement/rollback in a disposable local environment.
7. Record CPU, memory, PIDs, disk growth, duration, failure count, and report
   freshness against the approved resource envelope.

Do not call this a pilot or baseline.

## 6. Stage 4 — pilot readiness review

Prepare an owner packet containing the accepted PEIR evidence, clean Edge
release, KINGS scope, export hash, data-quality report, safety test results,
resource evidence, rollback, and unresolved limitations. The owner must
explicitly approve pilot activation and baseline rules. A conditional selection
is not activation.

## 7. Stage 5 — baseline measurement

Only after activation approval, freeze a valid period and dataset. Reconcile
signal, order, fill, position, and close identities; keep open/incomplete
records out of closed-outcome metrics. Include costs or mark them unavailable.
Hash the dataset/report and retain the exact code/config reference.

No baseline may be declared from the current 64 snapshots because snapshots
are not 64 outcomes and no independently verified closed-outcome/P&L sample is
available.

## 8. Stage 6/7 — diagnostics and controlled validation

Diagnostics may classify supported lifecycle/data-quality weaknesses. A
recommendation remains advisory and `PENDING_HUMAN`. Controlled validation must
preserve the approved baseline, use chronological/out-of-sample separation,
include declared costs/latency/fill assumptions, and have explicit stop and
rollback rules. No result promotes automatically.

## 9. Rollback and disablement

Rollback is the prior approved Edge artifact/config/report version or a bounded
service disablement. It must not modify PEIR, KINGS, orders, trades, strategy,
risk, or credentials. Preserve the failed-run/audit evidence and record the
owner decision that triggered rollback.

## 10. Current readiness decision

The KINGS implementation plan is complete. The authorized next action is to
close PEIR formal acceptance evidence and then perform the separately approved
local pipeline verification. No runtime implementation, deployment, pilot
activation, or baseline measurement is authorized by this document.
