# EDGE REFINER — DATA READINESS REPORT

**Status:** `BLOCKED — INSUFFICIENT VERIFIED PERFORMANCE DATA`  
**Mode:** Read-only evidence assessment  
**Last evidence re-verification:** 2027-01-01T18:37:03+01:00  
**Implementation or collection changes:** None

## Executive result

PEIR is operational locally and its edge intake is receiving KINGS snapshots,
but the data foundation is not yet ready for an independently verified Edge
Refiner performance pilot. The live PEIR volume contains 64 runtime Edge
snapshots with 64 unique snapshot identities. All 64 measurement timestamps
match KINGS
scan-run starts, but no provider outcome reconciliation is available.
KINGS has a running, observation-only Edge service, but its current report has zero confirmed
outcomes and zero paper outcomes. The available source data is useful for
lifecycle and operational diagnostics; it is not yet sufficient for outcome
calibration, deterioration detection, or objective improvement measurement.

## Evidence checked

| Source | Current evidence | Readiness |
|---|---|---|
| PEIR `edge_engine_performance` | 64 rows in the live PEIR volume with 64 unique snapshot identities and matching KINGS scan starts; current rows are bot-attested/paper/not-verified | **Operational intake PASS; independent evidence BLOCKED** |
| KINGS Edge Refiner live report | Current run `OK`, ready, observation-only, run 46; zero consecutive Edge failures | **Operationally ready, analytically insufficient** |
| KINGS outcome calibration | 0 confirmed outcomes, 0 paper outcomes, `insufficient_evidence=true`, profitability claim false | **BLOCKED for performance pilot** |
| KINGS lifecycle events | 112 accepted/qualified, 276 generated, 284 expired, 67 invalidated, 174 watching, 146 reopened in current report | **Usable for lifecycle diagnostics only** |
| KINGS missing coverage | Rejected, missed, near-miss, paper outcome, and confirmed outcome are unavailable in source | **Gap** |
| Owner-excluded candidate | Not assessed in this handoff under the current owner directive | **OUT OF SCOPE** |
| ORACLE, SHARK, HIPPO, SCORPIO | Not operational/in current pilot scope; no approved PEIR Edge snapshot evidence available | **DEFERRED** |

## Required field inventory

| Field | Current source | Provenance/coverage | Analytical suitability |
|---|---|---|---|
| Signal/candidate identifier | PEIR `signals` and `signal_lifecycle`; 36 KINGS rows | PEIR-recorded, source-authenticated | Usable for lifecycle joins |
| Bot identity | PEIR `source_bot`; current Edge rows are KINGS | Authenticated source identity | Usable |
| Instrument | KINGS source/lifecycle records contain symbol; current Edge snapshot has no instrument field | PEIR snapshot attribution incomplete | Not sufficient without a join |
| Direction | KINGS lifecycle records contain side; current Edge snapshot has no direction field | PEIR-recorded in source ledger only | Not sufficient in snapshot alone |
| Strategy version | Edge `edge_version=kings-edge.v1`; `strategy_ref=KINGS`; strategy version is not explicit | Bot-attested | Partial only |
| Configuration version | Not present in current Edge snapshot | Missing | Not suitable |
| Entry/exit timestamps and prices | PEIR execution/trade tables contain provider-linked fields; current open trade has entry data but no exit | Provider/PEIR ledger for available rows | Incomplete |
| Quantity/exposure | Execution orders contain quantity, notional, margin and leverage; current trade quantity is null | PEIR/provider-derived where populated | Partial |
| Realized P&L | Current Edge snapshots null; current open trade realized P&L null | No closed outcome in current sample | Not suitable for conclusions |
| Fees/funding/other costs | Not present in current Edge snapshots; trade cost fields are incomplete | Missing/partial | Not suitable for net analysis |
| Stop/target events and exit reason | PEIR has 1,414 protection-audit rows and execution protection fields | PEIR/provider-linked | Usable for protection diagnostics, not yet joined to Edge snapshots |
| Drawdown/risk | Snapshot fields exist but are null in latest row; runtime risk fields exist separately | Mixed provenance | Not suitable until joined and frozen |
| Market regime/context | Not included in current Edge snapshot | Missing | Not suitable |
| Rejections/invalidations/missed candidates | KINGS lifecycle/event source has invalidation/expiry data; PEIR snapshot does not carry all categories | Source-dependent, incomplete for rejected/missed/near-miss | Partial only |

The inventory confirms the connection is real but the current snapshot is not
yet a complete independent performance dataset.

## KINGS current readiness detail

The deployed KINGS Edge service and live PEIR volume were read through their internal health/report
surface. The observed state was:

- `ready=true`, `observation_only=true`, `last_run_status=OK`;
- `run_id=46`, `consecutive_failures=0`;
- source database opened by the Edge service as `/data/kings.sqlite3`;
- `confirmed_outcome_count=0`, `paper_outcome_count=0`;
- `insufficient_evidence=true`, `profitability_claim=false`;
- PEIR contains 64 KINGS Edge snapshots, all currently bot-attested and not
  independently verified; the latest snapshots report `closed_trades=0` and
  `realized_pnl=null`;
- unavailable source event classes: `REJECTED`, `MISSED`, `NEAR_MISS`,
  `PAPER_OUTCOME`, and `CONFIRMED_OUTCOME`.

The report also contains provider-health observations and alert-delivery
records, but those are not equivalent to fills or realized outcomes. A price
touch is not a fill, and an accepted signal is not a trade outcome.

## Data-quality risks

1. **No independent PEIR evidence:** the central handoff has rows, but they are
   bot-attested and not independently reconciled.
2. **No outcome population:** calibration, expectancy, drawdown, and profit
   factor cannot be validated from zero confirmed/paper outcomes.
3. **Missing adjudication:** rejected candidates, missed opportunities, and
   near-misses are not first-class source records in KINGS.
4. **Cost incompleteness:** fees, funding, slippage, and execution latency are
   not a complete, immutable measurement basis in the current Edge report.
5. **Provider freshness:** current KINGS evidence marks provider observations
   as stale/unavailable where the source does not provide fresh evidence; Edge
   correctly treats that as insufficient rather than imputing values.
6. **Version linkage:** PEIR's intake has edge and Git fields, but strategy
   version, measurement dataset fingerprint, instrument/timeframe scope, and
   outcome provenance are not all mandatory.
7. **Cross-system reconciliation:** no evidence currently joins a bot snapshot
   to PEIR-confirmed execution/order/fill rows for the same period.

## Required readiness contract before pilot

The pilot dataset must be frozen and reproducible. At minimum it must include:

- bot identity, Edge identity/version, strategy reference, artifact digest, and
  baseline reference;
- measurement period with timezone and source clock checks;
- instrument, direction, timeframe, and strategy-method scope;
- signal population counts with explicit accepted, rejected, expired,
  invalidated, missed, near-miss, open, and closed states;
- execution identities and provider-confirmed fills where applicable;
- realized P&L, fees, funding, slippage, and net-cost method, or explicit
  `UNAVAILABLE` labels;
- data-quality, stale-input, missing-input, and reconciliation results;
- deterministic dataset hash and report hash;
- source provenance distinguishing bot attestation from independent
  verification;
- append-only ingestion and approval records.

## Readiness decision by bot

| Candidate | Data completeness | Stability/coverage evidence | Pilot status |
|---|---|---|---|
| KINGS | Best available source access; 64 PEIR snapshots; outcome history insufficient | Two approved symbols, running isolated Edge service, and live PEIR handoff; snapshots remain bot-attested | **CONDITIONAL CANDIDATE** |
| Owner-excluded candidate | Not assessed by owner instruction | No readiness conclusion is made | **OUT OF SCOPE** |
| ORACLE | No PEIR Edge evidence | Must become operational and be separately approved | **DEFERRED** |
| SHARK | No PEIR Edge evidence | Must remain independent; no shared pilot state allowed | **EXCLUDED from current pilot** |
| HIPPO | No PEIR Edge evidence | Must become operational and be separately approved | **DEFERRED** |
| SCORPIO | No PEIR Edge evidence | Must become operational and be separately approved | **DEFERRED** |

## Data-readiness gate

**Decision: BLOCKED for independent performance analysis.** PEIR operational
intake is verified, so the next safe action is to independently reconcile the
existing KINGS snapshots to PEIR/provider evidence and freeze the first
baseline dataset. Do not tune, calibrate, compare strategies, or declare the
pilot started until that reconciliation and formal PEIR acceptance are closed.

