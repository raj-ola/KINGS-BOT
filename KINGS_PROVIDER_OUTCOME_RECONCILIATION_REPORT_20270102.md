# KINGS Provider Outcome Reconciliation — Stage 10

**Observed:** 2027-01-02T10:43:02+01:00  
**Scope:** KINGS only; BloFin Demo provider outcome evidence  
**Decision:** `PARTIAL — PEIR RUNTIME SAFETY RESOLVED; HISTORICAL RECONCILIATION BLOCKED`

## Provider source captured

An authenticated BloFin Demo session was inspected read-only through the
provider's Order Center. The selected date range was 2026-12-27 through
2027-01-02. The provider UI exposed:

- 13 closed KINGS position-history rows;
- 39 trading-history/fill rows across two pages;
- provider-side position P&L, closed P&L, trading fees, funding fees,
  quantities, sides, prices, and open/close timestamps.

The normalized position-history capture is preserved at
`KINGS_BLOFIN_DEMO_POSITION_HISTORY_20270102.jsonl`:

- rows: `13`;
- SHA-256: `42ECB83D8368E59836350C8E36291F19C49E34C86F50D15C7A6B383F94B73633`;
- JSONL validation: `PASS`.

The provider capture is genuine Demo-account UI evidence, not a synthetic
fixture. The UI did not expose stable provider-position IDs in the visible
position-history rows, so the capture is source evidence but not by itself an
exact API-level join artifact.

## Provider-side totals from the captured closed positions

| Measure | Total |
|---|---:|
| Closed positions | 13 |
| Position P&L | `183.51 USDT` |
| Closed P&L | `208.28 USDT` |
| Trading fees | `-24.55658464 USDT` |
| Funding fees | `-0.20080031 USDT` |
| Closed P&L + fees + funding | `183.52261505 USDT` |

The totals are provider-source observations for this seven-day UI window. They
are not a profitability claim or a frozen Edge baseline.

## PEIR comparison, read-only

The live PEIR SQLite volume was queried with `mode=ro` and
`PRAGMA query_only=ON`. At the observation time it contained 21 KINGS rows with
`status=FILLED` and `position_state=CLOSED`:

- 13 rows with non-null `provider_realized_pnl`;
- 8 rows with null `provider_realized_pnl`;
- raw non-null PEIR row sum: `-30.063300000000004 USDT`;
- the raw row sum is not a valid final total because multiple rows represent
  fragments of the same provider position;
- the live PEIR readiness state is now `execution_ready=true`; `/ready` and
  `/health` returned 200 after the verified image replacement;
- the previously active provider-position safety failure is cleared for the
  current residual row, which is now `OPEN` with
  `provider_exit_lookup_status=VERIFIED` and reason
  `blofin.net_position_residual_after_verified_offset:1000149803061`.

## Confirmed mismatches

1. Provider position identity `BLOFIN:DEMO:NEAR-USDT:1000001304036` is present
   on both `kings:17:g1:r1` and `kings:17:g1:r2`. PEIR represents the pair as
   signed quantity `-111.2`, while the provider UI shows the corresponding
   closed position as `-1,112 NEAR` with closed P&L `187.37 USDT`.
2. Other PEIR/provider quantity joins are also materially scaled or fragmented:
   for example, PEIR acceptance-cleanup quantity `59.5` corresponds to the
   provider UI position quantity `595 NEAR`, and the PEIR AAVE fragments around
   `92.75–92.76` aggregate to `323.6` while the provider UI closed position is
   `32.36 AAVE`.
3. Timestamp and price matching identifies likely corresponding positions, but
   the visible UI capture does not expose the stable provider-position ID needed
   to prove a one-to-one join for every fragment.

These are reconciliation failures, not evidence that Edge should repair PEIR.
Edge remains read-only and advisory; it cannot rewrite, merge, or reinterpret
PEIR execution records.

## Root-cause verification

BloFin's public instrument metadata reports `contractValue=10` for NEAR-USDT
and `contractValue=0.1` for AAVE-USDT. PEIR's BloFin adapter already applies
those contract values in `quantity_for_margin` and `notional_for_quantity`, and
the current safety check compares raw provider and PEIR contract quantities.
The focused PEIR BloFin/runtime regression suite passed `55/55` on the final
source/artifact verification run.

Therefore this was not safely resolved by multiplying or dividing displayed
quantities. The source-level residual attribution fix was built, tested, and
deployed through the verified `peir:netting-fix-20270102` image. It matched one
`EXTERNAL_OFFSET_RESOLVED` activity, preserved the raw ledger row, changed the
current row to `OPEN`, and verified the residual lookup without rewriting
historical quantities or bypassing the safety latch. The runtime safety gate is
resolved for this case; the historical closed-fragment reconciliation remains
unresolved.

## Gate disposition

The independent provider-source gate is **partially resolved**: genuine BloFin
Demo outcome evidence was obtained and hash-recorded, and the live PEIR safety
gate now passes. The exact PEIR-to-provider historical reconciliation gate
remains **blocked** by the confirmed quantity scale mismatch, duplicated
provider identity, missing provider IDs in the UI capture, and null PEIR P&L
rows.

PEIR formal operational acceptance and any Phase 2B frozen baseline remain
blocked. No profitability, calibration, or strategy-change recommendation is
authorized from this sample.

## Required resolution

The PEIR source checkout now contains a bounded, fail-closed resolution for the
specific verified net-position residual pattern. The adapter's
`_verified_net_position_residual` helper requires exactly one matching
`EXTERNAL_OFFSET_RESOLVED` activity for the residual quantity before it can
attribute the remaining provider position. Unresolved quantities still fail
closed; historical ledger rows are not rewritten and the readiness latch is
not bypassed.

The source correction was independently verified with the focused PEIR BloFin
and runtime suite: `55 passed in 36.50s`. The committed release image
`peir:release-20270102` has manifest
`sha256:7aff1927c2bc0997db197ab69753f41bb4aef586244705ec228f3ebb0c8f3045`;
the embedded `peir/blofin_execution.py` SHA-256 is
`9DD19B5E88B23701D207DA0C987B4203B7EB63F0C4EB9B9AF3160E1B27FA9DB6`, matching
the committed host source. A network-disabled container inspection confirmed the
residual helper, residual reason, and fail-closed net-exposure control are
present. This closes the source-level recurrence defect and establishes a
regression guard for future builds.

The approved bounded local replacement was completed. The running `peir:dev`
container now uses image manifest
`sha256:7aff1927c2bc0997db197ab69753f41bb4aef586244705ec228f3ebb0c8f3045`,
matches the committed audited source SHA-256
`9DD19B5E88B23701D207DA0C987B4203B7EB63F0C4EB9B9AF3160E1B27FA9DB6`, and returned `/live`, `/ready`, and
`/health` 200. No orders, credentials, strategies, or PEIR historical rows
were modified. Formal PEIR acceptance is still not claimed because the
independent acceptance record and historical outcome reconciliation remain
separate gates.

Exact historical reconciliation still requires either:

1. a protected BloFin Demo API/export containing stable provider position IDs,
   order IDs, fill IDs, fees, funding, close times, and realized P&L; or
2. a PEIR owner-approved corrected reconciliation artifact that proves the
   mapping without changing historical records.

The corrected source must remain under the PEIR branch's existing change
control, and the runtime image must be rebuilt from the verified source rather
than reused from `peir:dev`. It must not write a corrective value directly into
the live database. Any future change to residual attribution must retain the
regression cases for contract-value conversion, external offsets, partial
netting, restart, and fail-closed protection ownership.

No secret should be pasted into chat, committed, logged, or placed in the
repository. Any future credential/session use remains bounded read-only and
must not place, modify, or cancel orders.

## Current status

The owner-approved KINGS PEIR export, isolated Edge target verification,
provider-source capture, source/artifact recurrence control, and bounded PEIR
runtime replacement are complete. The project remains
`PARTIAL — HISTORICAL PROVIDER RECONCILIATION AND EDGE ACTIVATION OPEN`.
