# KINGS EDGE REFINER — FINAL ENGINEERING DESIGN

**Status:** `DESIGN COMPLETE — ACTIVATION NOT READY`  
**Owner scope:** KINGS only  
**Pilot universe:** NEARUSDT and AAVEUSDT only  
**Operating mode:** Advisory, validation-only, read-only  
**Design timestamp:** 2027-01-01T22:47:21+01:00  

## 1. Purpose and hard boundaries

The engine is an isolated evidence system for KINGS. It ingests approved PEIR
JSON/JSONL exports, preserves provenance, performs historical diagnostics,
evaluates outcomes when they are independently reconciled, and produces
versioned advisory recommendations for owner review.

It must never write to PEIR or KINGS, place or manage orders, access exchange
credentials, alter strategy/configuration/risk/execution, communicate with
another bot, or promote a recommendation automatically. A recommendation is a
documented hypothesis until it passes isolated validation and receives
explicit owner approval.

## 2. Trust boundaries and data flow

```text
Approved PEIR JSON/JSONL export (read-only mount)
                    |
       bounded, single-flight collector
                    |
     schema/provenance/identity validator
                    |
       append-only KINGS Edge evidence store
                    |
      analytics -> versioned recommendation
                    |
 owner review -> isolated validation -> owner decision
```

The collector has no network dependency in the approved operating mode. It
reads only a mounted export, with a five-minute bounded collection interval,
one in-flight collection, bounded input size, and fail-closed handling of
invalid or conflicting records. The Edge evidence store is on a separate
volume with 30-day retention. The PEIR source is never mounted read-write.

### Component boundary

```text
                 [Owner review boundary]
                         ^
                         |
 [Read-only export] -> [Collector] -> [Validator]
                              |            |
                              v            v
                       [Evidence store] [Quarantine]
                              |
                              v
                 [Analytics / replay / report]
                              |
                              v
                    [Versioned advisory record]
```

The collector, validator, evidence store, analytics, and report surfaces are
separate responsibilities. The owner-review boundary is the only path that can
authorize a future change; no component in this engine has a promotion or
execution capability.

### Failure boundaries

```text
Export failure  -> intake boundary stops; prior evidence is preserved
Validation failure -> quarantine boundary; analysis excludes the record
Storage/resource failure -> persistence boundary stops; owner is alerted
Analytics failure -> report boundary marks run failed; no recommendation is issued
Owner rejection -> governance boundary supersedes/rejects the proposal
```

Failures do not cross into KINGS strategy, execution, PEIR mutation, or any
other bot boundary.

## 3. Data contracts and provenance

Every accepted record must carry, or be rejected as incomplete:

- `source_bot=KINGS`;
- stable `snapshot_id`, `edge_id`, `edge_version`, and `strategy_ref`;
- configuration/artifact reference when available;
- `measured_at`, `period_start`, and `period_end` with timezone;
- sample count, closed-trade count, and outcome fields;
- source export identifier, source cursor, export timestamp, and raw-input hash;
- environment and evidence classification;
- validation result and rejection reason when not admitted.

Evidence classification is explicit:

| Class | Meaning | Allowed use |
|---|---|---|
| `BOT_ATTESTED` | The bot supplied the value; PEIR stored it without independent reconciliation | Operational diagnostics only; no profitability claim |
| `PEIR_RECORDED` | PEIR recorded the identity/lifecycle value | Attribution and lifecycle joins |
| `PROVIDER_RECONCILED` | Provider-linked record reconciles to PEIR identity and timestamps | Outcome analysis when complete |
| `INDEPENDENTLY_VERIFIED` | An approved reviewer or reproducible verification independently checked the record | Baseline, calibration, and recommendation evidence |
| `REJECTED` | Schema, identity, freshness, provenance, or conflict failure | Audit only; never analyzed as accepted evidence |

### Field-status classification

| Field group | Status at design time | Treatment |
|---|---|---|
| `source_bot`, `snapshot_id`, `edge_id`, `edge_version` | Required/contracted | Verified from an accepted export; reject if absent or conflicting |
| `strategy_ref`, configuration/artifact reference | Partial/possibly missing | Preserve source value; never infer a version |
| `measured_at`, period bounds, export timestamp | Required/contracted | Validate timezone, ordering, freshness, and clock policy |
| sample and closed-trade counts | Bot-attested until reconciled | Diagnostics only until independently verified |
| order/fill/trade/outcome IDs | Unverified until joined | Use identity chain; quarantine orphan or ambiguous rows |
| fees, funding, slippage, cost method | Missing/partial in current evidence | Exclude net metrics until complete or label unavailable |
| realized P&L | Missing in current sample | Never derive from price touches or open positions |
| drawdown/risk metrics | Derived only from verified outcome series | Record formula and window with every report |
| market regime/context | Not present in the current contract | Do not fabricate; mark unavailable |
| provenance, raw hash, cursor, validation result | Edge-derived control fields | Write once for each admitted/rejected record |

## 4. Identity, lifecycle, and outcome attribution

The join key is a versioned identity chain, not symbol/time proximity:

`bot_id -> strategy_ref -> signal_id -> snapshot_id -> order_id/fill_id -> trade_id -> outcome_id`.

The engine must retain one-to-many relationships, reopened signal generations,
partial fills, partial exits, and open/incomplete states. An open position is
not a closed outcome. A market-price touch is not a fill. Realized P&L is
admitted only when entry, exit, quantity, fees, funding/cost treatment, and
provider/PEIR reconciliation are complete.

Any missing or conflicting identity causes the record to be quarantined with a
durable reason. It must not be repaired by inference.

## 5. Analytics and calibration

The analysis layer operates on immutable accepted evidence and keeps long and
short, symbol, timeframe, strategy version, and configuration version
populations separate. It may calculate:

- sample counts and missingness;
- signal-to-lifecycle conversion and rejection/expiry rates;
- time-to-event distributions;
- independently reconciled win/loss, expectancy, drawdown, costs, and
  profit-factor metrics only when sample and provenance gates pass;
- deterioration and drift indicators against a frozen approved baseline;
- data freshness, duplicate, conflict, and coverage health.

It must not infer performance from snapshots, notifications, price touches,
open trades, or bot-attested P&L. High-frequency collection improves
freshness—not statistical sufficiency. Calibration frequency must remain
bounded by the five-minute single-flight collector and a documented analysis
window; no overlapping workers or unbounded historical scans are allowed.

### Metric definitions and availability

| Metric | Formula / method | Required inputs | Exclusions | Current availability |
|---|---|---|---|---|
| Acceptance rate | accepted lifecycle events / eligible lifecycle events | event IDs, eligibility status | malformed, stale, duplicate, conflicting rows | Lifecycle diagnostic only |
| Expiry/invalidation rate | terminal expiry or invalidation events / eligible events | lifecycle state and terminal timestamp | open/incomplete generations | Lifecycle diagnostic only |
| Outcome win rate | closed profitable trades / all reconciled closed trades | entry/exit, quantity, costs, outcome status | open, partial, ambiguous, unreconciled trades | Blocked; no verified closed sample |
| Net expectancy | sum of reconciled net P&L / reconciled closed trades | realized P&L, fees, funding, slippage, sample count | missing-cost or bot-attested rows | Blocked |
| Drawdown | peak-to-trough decline over ordered reconciled net P&L | ordered closed outcomes and period | open/incomplete outcomes, look-ahead | Blocked |
| Profit factor | gross positive net P&L / absolute gross negative net P&L | reconciled closed outcomes and cost method | zero/unknown denominator, incomplete costs | Blocked |
| Drift indicator | predeclared distance between current and frozen baseline distributions | frozen baseline, current accepted population | insufficient sample or changed contract | Design only until baseline exists |
| Evidence freshness | current time minus latest accepted source timestamp | source timestamp and clock policy | stale/invalid timestamps | Operational control |

Every report records the input hash, window, sample size, exclusions, formula
version, and whether the result is diagnostic, verified, or blocked.

## 6. Recommendations and versioning

Recommendations are advisory records containing:

- recommendation ID and immutable parent evidence set;
- engine/design version and source artifact digest;
- finding, affected population, confidence, limitations, and expected effect;
- baseline and proposed comparison definition;
- validation protocol, stop criteria, rollback reference, and owner decision
  status;
- creation, review, approval/rejection, and supersession timestamps.

The engine cannot edit a live strategy/configuration/risk file, call a
promotion endpoint, or emit an execution instruction. An approved change must
be applied by a separate owner-controlled workflow and then re-ingested as a
new version for validation.

### Versioning model

The following versions are independent and immutable once referenced by a
report: engine release, export/schema contract, validation/rule set, feature
definition set, recommendation, and validation experiment. A report stores all
of these version identifiers plus the source export hash and code/artifact
digest. Compatibility changes require a new schema version, migration note,
fixture coverage, and owner review; silent in-place changes are prohibited.

## 7. Validation and baseline policy

Before any pilot recommendation can influence a decision:

1. Freeze the approved KINGS baseline, sample window, cost method, and
   out-of-sample split.
2. Reconcile the export to PEIR/provider records and reject incomplete rows.
3. Replay historical records without look-ahead or data leakage.
4. Run isolated shadow/paper validation against the unchanged baseline.
5. Compare predeclared metrics, confidence bounds, coverage, and failure rates.
6. Require owner review of the complete evidence package.

The current package cannot execute these steps because formal PEIR acceptance,
a genuine approved export, and independently reconciled closed outcomes are not
verified.

## 8. Security and governance

- No exchange, broker, PEIR-write, KINGS-write, or notification credentials are
  available to Edge Refiner.
- Interfaces are authenticated where exposed; secrets are injected by the
  approved environment and never placed in reports, logs, or the evidence DB.
- The evidence store is separate from PEIR and KINGS, append-oriented, access
  controlled, and retained for 30 days unless a separately approved policy
  changes that period.
- Every accepted/rejected record, analysis run, recommendation, and owner
  decision is auditable.
- Scope enforcement rejects any source bot other than KINGS and any instrument
  outside the approved KINGS universe.

## 9. Reliability and resource controls

- One bounded collector flight at a time; overlapping runs are rejected.
- Input size, row count, processing time, and report size are bounded.
- Invalid exports fail closed and preserve the last known evidence state.
- Cursor/hash idempotency prevents duplicates; conflicts are quarantined.
- Retention pruning is limited to the separate Edge evidence volume.
- Health reports distinguish liveness, readiness, last successful collection,
  last analysis, evidence age, rejection counts, and failure streak.
- No runtime action is taken during source outage, stale export, schema drift,
  disk pressure, or lock contention.

## 10. Interfaces

| Interface | Direction | Contract | Mutation |
|---|---|---|---|
| PEIR export mount | PEIR -> Edge | JSON/JSONL, versioned, read-only | None |
| Edge evidence store | Edge internal | Append-oriented evidence and audit records | Edge-local only |
| Report/readiness surface | Edge -> owner | Authenticated status and report data | None |
| Owner decision record | Owner -> governance | Approval/rejection/version/scope | Human-controlled |
| Isolated validation input | Approved test path -> Edge | Frozen candidate/baseline artifacts | No live mutation |

## 11. Monitoring and failure modes

Required signals include export age, last successful collection, single-flight
lock state, rows accepted/rejected, duplicate/conflict count, provenance mix,
outcome count, analysis duration, evidence DB size, retention result, and
recommendation status. Alerts are informational and cannot trigger strategy or
execution changes.

| Failure | Safe response |
|---|---|
| Missing export | Mark not ready; do not reuse as current evidence or synthesize rows |
| Invalid schema/version | Quarantine export and record reason |
| Duplicate/conflicting snapshot | Keep first accepted identity, quarantine conflict, require review |
| Stale timestamps | Reject for current window; retain audit reason |
| PEIR identity mismatch | Reject and stop the affected analysis run |
| Open/incomplete trade | Keep open; do not calculate realized outcome |
| Disk/retention pressure | Stop collection, preserve evidence, alert owner |
| Worker overlap | Refuse second flight and record the collision |
| Recommendation validation failure | Mark recommendation rejected/insufficient; no promotion |

## 12. Design conclusion

The design is implementation-ready in structure but not operationally ready.
Its hard gates are PEIR formal acceptance, a genuine approved export,
independent outcome reconciliation, external design review, and explicit owner
authorization for any implementation/activation step. No current evidence
supports bypassing those gates.

