# KINGS EDGE REFINER — REQUIREMENTS AND ACCEPTANCE CRITERIA

**Status:** Design requirements complete; implementation/activation gates remain open  
**Scope:** One isolated KINGS Edge Refiner Engine  
**Acceptance rule:** A requirement is not accepted from documentation alone; the listed evidence must be produced in the approved environment.

## Requirement matrix

| ID | Requirement | Acceptance evidence | Current status |
|---|---|---|---|
| KER-001 | The engine is dedicated to KINGS and only NEARUSDT/AAVEUSDT | Config, contract tests, runtime health, report scope | **DESIGN PASS** |
| KER-002 | No other bot state, credentials, reports, or communications are accessible | Container mounts, imports, network policy, negative isolation test | **DESIGN PASS / TEST REQUIRED** |
| KER-003 | PEIR input is read-only JSON/JSONL export or approved read-only source reference | Preflight and file-permission/read-only test | **DESIGN PASS / EXPORT ABSENT** |
| KER-004 | No PEIR write client or PEIR mutation path exists | Static dependency scan and negative integration test | **DESIGN PASS** |
| KER-005 | No order, position, strategy, risk, configuration, or credential write path exists | Static scan, import boundary test, write-attempt negative tests | **DESIGN PASS** |
| KER-006 | Collection is bounded to 300 seconds and single-flight | Config/preflight and overlap test | **DESIGN PASS / TESTED LOCALLY** |
| KER-007 | Missing/empty/malformed/oversized input fails closed | Preflight and worker failure tests | **DESIGN PASS / TESTED LOCALLY** |
| KER-008 | Source bot is authenticated/attributed as KINGS | Contract validation and source identity evidence | **DESIGN PASS** |
| KER-009 | Snapshot identities are stable and conflict-safe | Duplicate/conflict replay test | **DESIGN PASS / TESTED LOCALLY** |
| KER-010 | Signal, lifecycle, order, trade, and position identities remain distinct | Contract joins and negative fill-attribution tests | **DESIGN PASS** |
| KER-011 | All required timestamps carry timezone and preserve source/ingestion times | Timestamp contract tests and fixture review | **DESIGN PASS / TESTED LOCALLY** |
| KER-012 | Out-of-order, stale, and clock-invalid records are classified, not repaired silently | Validator tests and audit records | **DESIGN PASS** |
| KER-013 | Strategy, configuration, artifact, dataset, and baseline versions are recorded or marked unavailable | Schema/contract inspection | **DESIGN PASS / SOURCE COVERAGE GAP** |
| KER-014 | Evidence provenance distinguishes bot-attested, PEIR-recorded, independently verified, paper/replay, and insufficient | Report and contract inspection | **DESIGN PASS** |
| KER-015 | No missing field is converted to zero or inferred outcome | Missingness tests and report review | **DESIGN PASS / TESTED LOCALLY** |
| KER-016 | Evidence, reports, audit entries, and run health are stored separately from KINGS | Volume/mount inspection and path test | **DESIGN PASS** |
| KER-017 | Local evidence retention is bounded to 30 days | Retention test and configuration evidence | **DESIGN PASS / TESTED LOCALLY** |
| KER-018 | Every ingestion, validation, conflict, report, proposal, and approval event is auditable | Audit-log query and deterministic report hash | **DESIGN PASS** |
| KER-019 | Reports are reproducible from a frozen export and declared code/config version | Re-run hash comparison | **DESIGN PASS / EXPORT REQUIRED** |
| KER-020 | Analysis separates operational pipeline metrics from outcome/performance metrics | Report schema and review | **DESIGN PASS** |
| KER-021 | P&L/cost/profitability metrics require independently reconciled closed outcomes | Negative fixture and source reconciliation evidence | **BLOCKED — NO CLOSED SAMPLE** |
| KER-022 | Long/short, symbol, method, timeframe, and environment are separately reported | Grouping tests and report inspection | **DESIGN PASS** |
| KER-023 | Recommendations are versioned, explainable, non-executable, and `PENDING_HUMAN` | Proposal schema and approval-state test | **DESIGN PASS** |
| KER-024 | No automatic recommendation or strategy promotion is possible | Static scan and negative action test | **DESIGN PASS** |
| KER-025 | The dashboard/report surface is authenticated, internal/read-only, and secret-free | Route/auth tests, redaction scan | **DESIGN PASS / DEPLOYMENT REQUIRED** |
| KER-026 | Resource, payload, retry, backpressure, and retention limits are explicit | Preflight/config and bounded-load test | **DESIGN PASS / LOCAL ONLY** |
| KER-027 | Liveness/readiness/freshness/failure/resource/audit health are observable | Health contract and monitoring test | **DESIGN PASS / DEPLOYMENT REQUIRED** |
| KER-028 | Disablement and rollback do not mutate KINGS or PEIR | Runbook and negative rollback test | **DESIGN PASS** |
| KER-029 | PEIR formal acceptance is current, signed, and within scope before activation | PEIR acceptance package | **BLOCKED — ACCEPTANCE OPEN** |
| KER-030 | Owner approval binds pilot, baseline, validation, and any live change | Dated owner decision and approval log | **PHASE 1B APPROVED; FUTURE ACTIONS SEPARATE** |

## Operational/pipeline acceptance gate

The following can be validated without outcome claims once a genuine PEIR export
is available:

- export presence/readability/size/format;
- KINGS attribution and schema validation;
- deterministic hash/cursor behavior;
- duplicate/conflict/replay behavior;
- stale/malformed/missing-data classification;
- 300-second single-flight behavior;
- separate writable evidence volume;
- 30-day retention;
- health/readiness and failure handling;
- secret/write/order/strategy negative tests;
- deterministic report generation.

## Outcome/performance acceptance gate

This gate is blocked. It requires an owner-approved frozen period containing
complete signal/lifecycle populations, provider-confirmed fills and closes,
fees/funding/slippage or explicit unavailable labels, source clock checks,
immutable dataset hashes, and independent reconciliation. Until then:

- no baseline P&L;
- no win rate or probability calibration;
- no profitability or improvement claim;
- no deterioration/drift conclusion;
- no strategy recommendation justified by performance.

## Release acceptance

Before any service activation, the owner-approved release package must include
a clean revision, artifact and configuration hashes, preflight PASS, read-only
input mount evidence, separate evidence-volume evidence, health/readiness
checks, backup/restore/rollback evidence, monitoring evidence, and a signed
approval record. This package is not present under the current PEIR acceptance
state.
