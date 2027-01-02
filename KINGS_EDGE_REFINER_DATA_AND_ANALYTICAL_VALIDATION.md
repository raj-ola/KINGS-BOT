# KINGS Edge Refiner — Stage 07 Data and Analytical Validation

**Stage:** 07 of 14  
**Verdict:** `PASS FOR DATA-QUALITY/FORMULA VALIDATION; PERFORMANCE BLOCKED — INSUFFICIENT OUTCOME DATA`  
**Scope:** KINGS only  
**Verified:** 2027-01-01T23:53:38+01:00  
**Engine version:** `1.3.0`  
**Runtime actions:** None

## Executive result

The supported data-quality controls, evidence classifications, reporting-window
behavior, formula calculations, missing-P&L exclusion, and reproducibility
controls were independently checked. They pass on the available synthetic
fixture and hand-calculated oracle.

The checked-in PEIR source database contains zero rows in the relevant tables.
The historical runtime counts therefore cannot be independently rejoined in
this workspace. No current genuine export, closed trade, realized P&L, fees,
funding, slippage, or cost-complete outcome is available. Strategy-performance
validation, calibration, improvement, profitability, win-rate, expectancy,
profit-factor, and drawdown claims are therefore **BLOCKED**.

## 1. Source completeness and lifecycle evidence

### Synthetic structural fixture

Source: `tests/fixtures/peir_edge_export.synthetic.jsonl`  
SHA-256: `0D521EF85DD5EFC3B7FBB66BFA34D24307BCAADC2AAF9D54BBB4D58C35FFB8CD`

| Check | Result | Interpretation |
|---|---:|---|
| Rows | 2 | Structural fixture only |
| `source_bot` values | `KINGS` only | Attribution PASS |
| Unique snapshot IDs | 2/2 unique | Identity PASS |
| Period continuity | First `period_end` equals second `period_start` | Window-order PASS |
| Closed trades | 0 | No performance population |
| Orders/fills/trades/lifecycle links | Not present in fixture | Not available, not inferred |

The fixture is deliberately marked bot-attested/paper and is excluded from
performance conclusions.

### Checked-in PEIR source

At the verification timestamp, the database
`C:\Users\user\Documents\PEIR LOCAL\PEIR-github-integration-20261229\data\peir.sqlite3`
was opened using SQLite URI `mode=ro` with `PRAGMA query_only=ON`.

| Table | Rows |
|---|---:|
| `edge_engine_performance` | 0 |
| `execution_orders` | 0 |
| `trades` | 0 |
| `signal_lifecycle_snapshots` | 0 |
| `notification_events` | 0 |

Because the checkout is empty, duplicate/orphan/lifecycle-linkage checks are
vacuous for this file and cannot validate the prior runtime sample. No source
record is reclassified as complete from this empty checkout.

## 2. Outcome, P&L and cost validation

The admission rule remains strict: an outcome requires a stable identity,
closed status, entry and exit information, quantity, realized P&L, and complete
provider/PEIR reconciliation. Fees, funding, slippage, and cost treatment must
be actual supported fields; they are not estimated.

| Population | Result |
|---|---|
| Independently reconciled closed trades | None available |
| Realized P&L | None available in current source |
| Fees/funding/slippage | Not available as a complete reconciled set |
| Open/incomplete records | Excluded from outcome metrics |
| Bot-attested snapshots | Excluded from performance conclusions |
| Notifications/price touches | Excluded as execution outcomes |

Performance validation result: **`BLOCKED — INSUFFICIENT OUTCOME DATA`**.

## 3. Independent formula verification

The engine’s calibration helper was checked against a hand-calculated,
synthetic-only fixture containing:

- WIN: entry 100, stop 95, quantity 1, realized P&L +10, therefore +2R;
- LOSS: entry 100, stop 95, quantity 1, realized P&L -5, therefore -1R;
- BREAKEVEN: entry 100, stop 95, quantity 1, realized P&L 0, therefore 0R.

Expected and returned values matched:

| Metric | Independent result |
|---|---:|
| Sample size | 3 |
| Wins / losses / breakeven | 1 / 1 / 1 |
| Win rate | 0.3333333333333333 |
| Gross expectancy | 0.3333333333333333R |
| Gross profit factor | 2.0 |
| Maximum drawdown | 1.0R |
| Wilson 95% interval | 0.0614903153 to 0.7923450449 |

The first hand-calculated oracle mistakenly expected zero drawdown; the
chronological cumulative sequence `2R, 1R, 1R` correctly yields a `1R`
peak-to-trough drawdown. The oracle was corrected and rerun; the final check
passed. This was a validation-oracle correction, not an engine defect.

A second check supplied a WIN without realized P&L. The engine retained the
outcome record but returned `gross_r=None`; the missing-P&L exclusion passed.

These values validate formula behavior only. They are not KINGS performance
results.

## 4. Windows, missingness and evidence linkage

- Synthetic periods are timezone-aware and contiguous.
- The current PEIR checkout has no rows, so current-window completeness is
  unavailable rather than zero performance.
- Missing periods, artifacts, baseline IDs, directions, outcomes, and costs
  remain explicit warnings/insufficiency states; no values are inferred.
- Input hashes, dataset IDs, evidence fingerprints, engine version, schema
  version, and baseline version are retained by the implementation.
- Replay tests from Stage 06 verified chronological partitions and rejected
  post-decision/post-entry leakage; those results are reused here.
- The current report uses engine `1.3.0`, report schema version from the source,
  proposal version `1.0.0`, and `baseline_version=UNPINNED`. No approved
  performance baseline exists.

## 5. Recommendation validation

No recommendation derived from a genuine current KINGS outcome dataset exists
for validation. The implementation’s proposal schema and human-review state
were tested previously, but no proposal is promoted or treated as an evidence-
backed strategy change.

Any future recommendation must reproduce its source IDs/hashes and evidence
window, rerun the analysis, compare against an unchanged frozen baseline, test
the hypothesis out of sample, assess downside and costs, and remain
`PENDING_HUMAN` until explicit owner review. The current stage produced no
recommendation and no improvement claim.

## 6. Version and reproducibility record

| Item | Value |
|---|---|
| Engine | `1.3.0` |
| Synthetic fixture hash | `0D521EF85DD5EFC3B7FBB66BFA34D24307BCAADC2AAF9D54BBB4D58C35FFB8CD` |
| Baseline version | `UNPINNED` |
| Proposal version | `1.0.0` |
| Current genuine PEIR export | Not verified |
| Current closed-outcome dataset | Not available |

## Stage 07 conclusion

`PASS — SUPPORTED DATA-QUALITY AND FORMULA CLAIMS REPRODUCED.`

`BLOCKED — STRATEGY-PERFORMANCE VALIDATION, CALIBRATION, AND IMPROVEMENT
MEASUREMENT REQUIRE INDEPENDENTLY RECONCILED CLOSED OUTCOMES AND REALIZED P&L.`

Stage 08 security, resilience, and resource verification has not started.

