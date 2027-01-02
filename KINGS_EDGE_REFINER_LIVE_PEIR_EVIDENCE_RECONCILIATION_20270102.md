# KINGS Edge Refiner — Live PEIR Evidence Reconciliation

**Observed:** 2027-01-02T09:24:53+01:00  
**Scope:** KINGS only; read-only inspection of the running local PEIR volume  
**Decision:** `EVIDENCE FOUND; EXTERNAL GATES NOT CLOSED`

## Method

The running local `peir:dev` container and its SQLite ledger were inspected
without changing PEIR, KINGS, credentials, orders, or runtime configuration.
SQLite was opened with `mode=ro` and `PRAGMA query_only=ON`. HTTP checks were
read-only. No secrets or protected values were read or printed.

## Current runtime result

| Check | Result | Evidence |
|---|---|---|
| PEIR liveness | PASS | `/live` returned HTTP 200. |
| PEIR health/readiness | **FAIL / DEGRADED** | `/health` and `/ready` returned HTTP 503 with `execution.provider_position_safety_failure`. |
| PEIR container security | OBSERVED | Root filesystem is read-only; protected secret mounts are read-only. This is PEIR evidence, not Edge target-mount evidence. |
| Provider state | NOT READY | The current health payload reports a NEARUSDT position-identity quantity mismatch and `execution_ready=false`: provider position `1000001304036` is represented by two KINGS open ledger rows, producing signed PEIR quantity `-111.2` versus provider quantity `-55.6`. |

## KINGS source-record inventory

The live PEIR volume contains current KINGS records, while the checked-in PEIR
checkout remains an empty source database. The live counts are:

| Table | KINGS rows |
|---|---:|
| `edge_engine_performance` | 71 |
| `execution_orders` | 45 |
| `trades` | 1 |
| `signal_lifecycle_snapshots` | 78 |
| `signals` | 47 |
| `notification_events` | 0 |

All observed rows in these tables are attributed to KINGS. The 71 Edge rows are
`source=BOT_ATTESTED`, `deployment_status=PAPER`, and have `closed_trades=0`
and `realized_pnl=NULL` in the latest samples. They are genuine PEIR records,
but they are not independently verified performance evidence.

## Closed-outcome reconciliation result

The live ledger contains 21 KINGS execution rows with `status=FILLED` and
`position_state=CLOSED`:

- 13 rows contain a provider-realized P&L value;
- 8 rows have no provider-realized P&L value;
- the raw row-level P&L sum is `-30.063300000000004`, but row-level addition is
  not valid as a final result because multiple rows share provider-position
  identities and represent fragments of the same position history;
- the PEIR health payload reports 6 unmatched orders and 27 unmatched fills;
- the current ledger therefore does not provide a complete, independently
  reconciled closed-outcome/P&L sample.

This evidence is sufficient to prove that genuine provider-linked records
exist. It is not sufficient to claim a frozen baseline, profitability, or
strategy improvement.

## Export and acceptance decision

- The owner-approved PEIR JSONL export is now recorded at
  `KINGS_PEIR_EDGE_EXPORT_20270102.jsonl` with its manifest hash.
- The export passed Edge preflight and one-shot ingestion; this closes the
  export gate for isolated validation, not PEIR formal acceptance.
- PEIR’s latest formal reports still state `LOCAL CORE: VERIFIED`,
  `OPERATIONAL ACCEPTANCE: OPEN`, and `NOT READY for final acceptance`.
- The owner independent-review acceptance record is now present and explicitly
  conditional on the unresolved PEIR safety and reconciliation evidence.
- A separate read-only BloFin Demo provider capture is preserved in
  `KINGS_BLOFIN_DEMO_POSITION_HISTORY_20270102.jsonl`.

## Gate disposition

| Gate | Disposition |
|---|---|
| PEIR formal acceptance | **OPEN** — live runtime is degraded and formal acceptance is still open. |
| Independent sign-off | **RECORDED — conditional owner sign-off**; no external third-party sign-off claimed. |
| Genuine approved export | **CLOSED for isolated validation** — owner-approved 71-row JSONL export and hash manifest. |
| Independently reconciled closed outcomes/P&L | **OPEN** — incomplete/null P&L and position-fragment mismatch remain. |
| Edge target read-only mount | **PASS — isolated target only** — read-only root, network none, PEIR bind `RW=false`. |
| Sustained capacity | **OPEN** — bounded 10-pass local evidence is not production sustained-capacity proof. |
| Recovery and backup | **PASS — isolated drill only** — restart and restore integrity passed. |

No gate is closed by inference from source rows. The safe status remains
`NOT READY — PEIR FORMAL ACCEPTANCE AND EXACT PROVIDER RECONCILIATION OPEN`.
