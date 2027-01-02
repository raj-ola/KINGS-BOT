# KINGS EDGE REFINER — ENGINEERING DESIGN

**Status:** `DESIGN COMPLETE — IMPLEMENTATION READINESS BLOCKED BY PEIR ACCEPTANCE`  
**System:** One isolated Edge Refiner Engine dedicated to KINGS  
**Mode:** Advisory, validation-only, read-only  
**Pilot:** KINGS only; NEARUSDT and AAVEUSDT only  
**Runtime change:** None under this work package  

## 1. Purpose and non-goals

The KINGS Edge Refiner is a separate evidence and analysis system. Its purpose
is to preserve source-attributed observations, evaluate data quality and
historical outcomes when they exist, identify supported weaknesses, and prepare
versioned recommendations for human review.

It does not trade, manage orders, alter KINGS strategy/configuration/risk,
write to PEIR, receive exchange credentials, or promote recommendations. It is
not a second strategy engine, execution engine, portfolio aggregator, or
cross-bot communication service.

## 2. Scope boundary

In scope:

- KINGS observations, lifecycle records, PEIR edge snapshots, and approved
  immutable source references.
- NEARUSDT and AAVEUSDT only.
- Long and short populations kept separate.
- Historical data/pipeline validation and isolated replay/paper validation
  after separate approval.
- Versioned reports, findings, recommendations, approval records, and rollback
  references.

Out of scope:

- Any other bot, shared multi-bot engine, cross-bot state, or portfolio-level
  strategy comparison.
- Live exchange access, order placement, order management, credentials, or
  automatic strategy modification.
- PEIR mutation, schema repair, deployment, restart, or release approval.
- Profitability, win-rate, P&L, or strategy-effectiveness claims without valid
  independently reconciled closed outcomes.

## 3. Component architecture and trust boundaries

```text
Approved PEIR JSON/JSONL export + approved KINGS read-only source references
                              |
                    bounded collector / validator
                              |
               append-only KINGS Edge evidence store
                              |
       data-quality report -> analysis -> versioned advisory proposal
                              |
                 owner review / isolated validation only
```

The recurring operating mode consumes only a mounted, read-only PEIR
JSON/JSONL export. A KINGS SQLite adapter may be used for explicit one-shot
diagnostic/replay work, opened with SQLite `mode=ro` and `PRAGMA query_only`.
Neither path writes to KINGS or PEIR.

The Edge process has its own service identity, evidence database, report path,
volume, audit log, and retention policy. It has no network path to another Edge
engine, no exchange/broker/Telegram credentials, and no imports from KINGS
strategy, manager, execution, or deployment modules.

## 4. Source and identity contracts

Every accepted snapshot must carry:

- `source_bot=KINGS`;
- stable `snapshot_id`, `edge_id`, and `edge_version`;
- `strategy_ref`, configuration/artifact reference when available;
- `measured_at` and, when available, `period_start`/`period_end` with timezone;
- sample and closed-trade counts;
- deployment/environment label;
- provenance state and validation detail;
- deterministic raw-input hash and source cursor.

Signal, order, trade, and lifecycle identities must remain distinct:

| Entity | Required identity | Join rule |
|---|---|---|
| Signal/candidate | `signal_id` plus source bot and revision | Never replace a revision; preserve supersession/lineage |
| Lifecycle event | `lifecycle_event_id` or deterministic hash | Event type and event timestamp are immutable |
| Order | PEIR/provider order ID plus source bot | Do not treat an intent as a fill |
| Trade/position | PEIR trade/position ID plus provider identity | Close only from provider/user-confirmed records |
| Edge snapshot | `(source_bot, snapshot_id)` | Same identity/same hash is duplicate; same identity/different hash is conflict |

## 5. Time, freshness, ordering, and replay

- Store timestamps in UTC with the original timestamp retained for audit.
- Reject timestamps without timezone where the contract requires them.
- Preserve `measured_at`, source cursor, ingestion time, and provider event time
  separately.
- Detect period inversion, future timestamps beyond the approved clock policy,
  stale inputs, out-of-order cursors, malformed timestamps, and clock drift.
- Do not reorder source facts to manufacture a clean outcome sequence. Store an
  ordering exception and classify affected analysis as insufficient.
- Use stable cursors and raw hashes for replay detection.
- Identical replay is `DUPLICATE`; conflicting reuse is `CONFLICT` and never
  overwrites the first accepted record.
- The current local operating-mode cadence is 300 seconds and single-flight;
  a slow pass is skipped/failed rather than queued into a backlog.

## 6. Version and provenance attribution

The design records Edge version, strategy reference, artifact digest,
configuration reference, baseline ID, dataset hash, and report hash where
available. Missing version links are explicit gaps, never guessed from the
current checkout.

Evidence states remain separate:

- `BOT_ATTESTED`: supplied by KINGS through an authenticated PEIR path;
- `PEIR_RECORDED`: durably persisted by PEIR;
- `INDEPENDENTLY_VERIFIED`: reconciled to immutable source/provider records;
- `PAPER_OR_REPLAY`: isolated non-live validation;
- `INSUFFICIENT_EVIDENCE`: incomplete, stale, conflicting, or too small;
- `NOT_VERIFIED`: not established by current evidence.

## 7. Validation and completeness

The collector validates schema, attribution, symbol, direction, timestamp,
numeric ranges, environment labels, file size, JSON/JSONL structure, source
cursor, duplicate identity, conflict identity, and provenance. It retains
invalid/rejected records in the audit trail without treating them as valid
performance observations.

Completeness is reported by measurement period and separately for:

- generated, accepted, rejected, invalidated, expired, missed, and near-miss
  candidates;
- open, closed, confirmed, and paper outcomes;
- signals, orders, fills, cancellations, positions, protection events, and
  notifications;
- symbol, direction, timeframe, method, and environment.

Missing coverage is `UNAVAILABLE` or `INSUFFICIENT_EVIDENCE`; it is never zero.

## 8. Storage, retention, and audit trail

The isolated Edge evidence store contains normalized evidence, raw hashes,
validation results, source cursors, duplicate/conflict records, run health,
reports, proposals, and approval/audit events. The current approved local mode
uses a separate writable evidence volume and 30-day bounded retention. The
read-only input export is not mutated or deleted by Edge Refiner.

Every consequential operation records actor/system identity, timestamp, input
hash, output/report hash, status, error detail, and rollback reference. Reports
are atomically written to latest-only paths unless a separately approved audit
archive is enabled.

## 9. Analysis and feature definitions

Analysis is descriptive and evidence-gated:

- lifecycle counts and transition completeness;
- signal-to-order, order-to-fill, fill-to-close, and notification delivery
  reconciliation rates;
- stale/missing/conflicting input rates;
- latency distributions from source event to ingestion/report;
- duplicate, replay, and conflict rates;
- long/short, symbol, timeframe, method, and regime coverage;
- closed-outcome win/loss/breakeven counts only when outcome provenance is
  valid;
- gross/net P&L, costs, expectancy, drawdown, and profit factor only when
  provider-confirmed closed trades and cost fields are present and joined.

Current evidence has no independently verified closed-outcome sample for the
Edge Refiner. Therefore no P&L, probability, profitability, improvement, drift,
or strategy-effectiveness conclusion is allowed.

## 10. Recommendation workflow

The engine may create a versioned advisory proposal containing:

- immutable proposal ID/version;
- evidence and dataset hashes;
- affected KINGS scope and baseline reference;
- observed weakness and supporting metrics;
- hypothesis, expected benefit, trade-offs, and risks;
- leakage/multiple-comparison checks;
- isolated validation plan and out-of-sample policy;
- rollback plan;
- approval state `PENDING_HUMAN` until an owner acts.

The collector creates no automatic recommendations. No proposal reaches KINGS
strategy, configuration, risk, deployment, or execution paths.

## 11. Evidence packaging and reproducibility

Each report package must contain the source export hash, normalized dataset
hash, period/timezone, schema version, Edge artifact/configuration references,
validation result, missingness inventory, report hash, code revision, test
command/result, and limitations. A package is reproducible when a reviewer can
re-run it against the same immutable export and obtain the same normalized
records and classifications.

## 12. Baseline and validation approach

Operational/pipeline validation can proceed independently once an approved
export exists: schema validation, read-only behavior, idempotency, replay,
conflict handling, freshness, retention, report determinism, resource bounds,
and restart/disablement tests.

Outcome/performance validation is blocked until the dataset includes a frozen
measurement period, complete signal/outcome population, provider-confirmed
fills and closes, costs, and independent reconciliation. Baseline rules,
metrics, sample sufficiency, out-of-sample split, and stop conditions require
owner approval before calculation.

## 13. Safe failure behavior

The engine fails closed when the export is missing, empty, oversized, malformed,
wrong-format, stale, conflicting, or attributable to a non-KINGS source. It
records the failure, keeps prior evidence immutable, exposes degraded health,
and waits for a bounded next run. It never retries in a storm, fabricates a
record, downgrades an unknown value to zero, or changes trading behavior.

## 14. Security, resources, and monitoring

- No PEIR/exchange/broker/bot execution secrets are mounted.
- Input is read-only; evidence is the only writable volume.
- Internal endpoints are read-only and loopback/internal-network bound.
- Payload and export size are bounded; one worker is single-flight.
- Retention is bounded to 30 days in the approved local mode.
- Monitor liveness, readiness, last successful pass, pass age, failures,
  source freshness, duplicate/conflict rate, disk usage, CPU/memory/PIDs,
  report-write failures, and audit-store integrity.
- Alerting notifies the owner; alerts cannot change KINGS behavior.

## 15. Human approval, disablement, and rollback

Owner approval is required for the pilot scope, baseline, recommendation
validation, any proposed KINGS change, and any deployment/runtime action.
Disablement is a bounded service stop or configuration disablement that leaves
KINGS and PEIR unchanged. Rollback restores the last approved Edge artifact,
configuration, evidence/report version, and runbook state; it never rewrites
strategy, risk, order, trade, or PEIR records.

## 16. Design conclusion

The KINGS-specific design is complete and compatible with the safety boundary.
Implementation readiness remains blocked by PEIR formal acceptance evidence and
the absence of independently verified closed outcomes. This document does not
authorize implementation, deployment, pilot activation, or strategy changes.
