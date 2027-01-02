# KINGS EDGE REFINER — DATA AND API CONTRACTS

**Status:** Contract design complete; no runtime integration authorized in this work package  
**Contract owner:** KINGS Edge Refiner, subject to PEIR owner acceptance  
**Contract version:** `kings-edge-refiner.contracts.v1`

## 1. Contract principles

- KINGS-only attribution is mandatory.
- PEIR input is a read-only JSON/JSONL export; no PEIR write API is used.
- Raw records are hashed before normalization.
- Unknown, missing, stale, conflicting, or unverifiable values remain explicit.
- Identical replay is idempotent; conflicting reuse is retained as a conflict.
- Paper/replay/live/Demo and bot-attested/PEIR-recorded/independently verified
  evidence never collapse into one metric.
- Contracts are append-only from the Edge perspective; no prior evidence is
  overwritten.

## 2. PEIR export file contract

Accepted file types: `.json` and `.jsonl`. The approved local operating mode
uses a bounded export file mounted read-only. The current implementation limit
is 8 MiB unless a later owner-approved contract changes it.

Accepted JSON shapes:

```json
{"snapshots": [{"source_bot": "KINGS", "snapshot_id": "..."}]}
```

or a top-level array of snapshot objects, a single snapshot object, or one
snapshot object per JSONL line. Empty files and empty `snapshots` arrays fail
closed.

The file itself is not a performance claim. The export hash, byte size, source
path/mount identity, ingestion time, and row cursors are retained as provenance.

## 3. Edge snapshot schema

Required fields:

| Field | Type | Rule |
|---|---|---|
| `source_bot` | string | Must equal `KINGS` |
| `snapshot_id` | string | Stable, max 128 characters, unique per source bot |
| `edge_id` | string | Dedicated KINGS Edge identity |
| `edge_version` | string | Versioned artifact/engine identity |
| `measured_at` | ISO-8601 string | Timezone required; normalized to UTC |
| `sample_count` | non-negative integer | Never inferred |
| `closed_trades` | non-negative integer | Cannot exceed sample count |
| `status` | enum/string | Preserved and validated by source contract |
| `deployment_status` | enum/string | `PAPER`, `DEMO`, `LIVE`, or approved value; no inference |
| `source` | provenance enum | `BOT_ATTESTED`, `PEIR_RECORDED`, `INDEPENDENTLY_VERIFIED`, or `UNVERIFIED` |

Optional but strongly required for independent analysis:

`strategy_ref`, `artifact_digest`, `configuration_digest`, `baseline_id`,
`dataset_hash`, `period_start`, `period_end`, `instrument_scope`,
`direction_scope`, `timeframe_scope`, `outcome_refs`, `realized_pnl`,
`unrealized_pnl`, `win_rate`, `max_drawdown`, `profit_factor`, `fees`,
`funding`, `slippage`, `notes`.

Missing optional fields create warnings or `INSUFFICIENT_EVIDENCE`; they do not
become zeros.

## 4. Event and identity contract

If a future approved KINGS source projection is used, each event must preserve:

```text
source_bot
signal_id + signal_revision
lifecycle_event_id
order_id / provider_order_id
trade_id / provider_position_id
event_type
symbol
direction
method / timeframe
event_time_utc
source_record_hash
environment
provenance
```

Join rules:

- signal generation/qualification is not an order;
- order acceptance is not a fill;
- a price touch is not a fill;
- an open position is not a closed trade;
- a provider-confirmed close is required for realized P&L;
- one event identity cannot be silently reused for a different payload.

## 5. Validation result contract

Every input row receives:

- `accepted`: boolean;
- `validation_status`: `VALID`, `INSUFFICIENT_EVIDENCE`, or `INVALID`;
- `provenance_status`;
- `raw_hash`;
- `snapshot_key`;
- normalized data;
- errors and warnings;
- dataset ID and deterministic source cursor;
- ingestion timestamp.

Storage actions are:

| Condition | Action |
|---|---|
| New valid/structurally accepted identity | Store one immutable row and audit `ACCEPT` |
| Identical identity and raw hash | Store no second row; audit `DUPLICATE` |
| Same identity, different raw hash | Store no overwrite; audit `CONFLICT` |
| Structural/attribution error | Store rejection detail; exclude from valid analysis |
| Missing provenance/outcome fields | Store explicit `INSUFFICIENT_EVIDENCE` classification |

## 6. Report contract

The latest report must include:

- schema and Edge version;
- KINGS scope and approved symbols;
- collection mode and retention;
- dataset IDs/hashes and evidence fingerprint;
- snapshot-intake counts and provenance groups;
- event/lifecycle/outcome counts;
- freshness, stale, missing, duplicate, and conflict counts;
- operational pipeline metrics;
- outcome metrics only when eligible;
- limitations and unavailable source fields;
- no-profitability/no-automatic-change flags.

Report hashes must be reproducible from the same frozen input and code/config
version. Atomic latest-only writes are permitted; history retention requires
separate owner approval and bounded storage.

## 7. Recommendation contract

Recommendations are local, non-executable records with:

- immutable `proposal_id` and `proposal_version`;
- KINGS/Edge/strategy/artifact/baseline references;
- evidence dataset/report hashes;
- observed weakness and supporting metrics;
- hypothesis, expected impact, trade-offs, risks;
- leakage and multiple-comparison checks;
- isolated validation plan;
- rollback plan;
- `PENDING_HUMAN` approval state.

There is no API that promotes a proposal into KINGS strategy/configuration/risk
or execution. Approval is recorded outside the collector and requires a
separate owner change-control action.

## 8. Read-only service contract

If the local service is later activated, these endpoints are read-only:

| Endpoint | Contract |
|---|---|
| `GET /live` | Process liveness and KINGS/observation-only identity |
| `GET /ready` | HTTP 200 only after a recent successful bounded pass; otherwise 503 |
| `GET /health` | Readiness, pass age, failure count, source mode, retention, safety flags |
| `GET /report` | Latest generated report; no mutation |

No endpoint accepts PEIR writes, KINGS writes, order commands, credential
values, strategy changes, or recommendation promotion.

## 9. Future outcome export requirements

Before Phase 2B baseline measurement, the approved export must include or
reference:

- frozen `period_start`/`period_end` and timezone;
- dataset and artifact hashes;
- accepted/rejected/expired/invalidated/missed/near-miss populations;
- order, fill, cancellation, position, and close identities;
- provider-confirmed entry/exit prices and quantities;
- fees, funding, slippage, and cost treatment;
- realized P&L source and reconciliation status;
- protection/stop/target lifecycle;
- data-quality and stale-input results;
- explicit `INDEPENDENTLY_VERIFIED` provenance where applicable.

Until these fields are present and reconciled, the report must remain
`INSUFFICIENT_EVIDENCE` for performance conclusions.

## 10. Contract acceptance

The contract is design-ready for static review and synthetic contract tests.
Runtime acceptance is blocked by the missing formal PEIR acceptance decision,
the absent genuine export for activation, and the absence of a closed,
independently reconciled performance sample.
