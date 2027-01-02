# KINGS Edge Refiner — Phase 2B Baseline Lock

**Recorded:** 2027-01-02T14:31:00+01:00  
**Decision:** `FROZEN_INSUFFICIENT_SAMPLE — AUDIT HOLD ONLY`  
**Engine baseline state:** `UNPINNED`  
**Scope:** KINGS only; local Docker; advisory/read-only evidence

## Frozen evidence set

- Provider outcome artifact:
  `KINGS_PROVIDER_POSITION_OUTCOMES_20270102.jsonl`
- Provider artifact SHA-256:
  `D08B8B05C640AC5048B131CD5009FF1F9EF77C370A80445942B1AFF926E9030B`
- Frozen period start:
  `2026-12-30T12:06:19.821000+00:00`
- Frozen period end:
  `2027-01-02T14:08:34.355000+00:00`
- Timezone: UTC in source records
- Provider position rows: `15`
- PEIR closed fragments: `23`
- Minimum Edge sample configured: `30`
- Cost evidence: provider position fees are present; complete fragment-level
  fee/funding allocation is not verified
- Baseline artifact owner: KINGS project owner

## Why this is not an operational baseline

The frozen set is deliberately retained as an audit hold point, not promoted
to a performance baseline. Fifteen position-level outcomes are below the
configured minimum sample of thirty, and seven provider positions are shared
by multiple PEIR fragments. Exact fragment-level P&L and cost allocation is
therefore not verified. The Edge report remains `baseline_version=UNPINNED`,
`insufficient_evidence=true`, and `automatic_recommendations=false`.

No calibration, profitability claim, recommendation, strategy change, or live
execution decision may use this lock as if it were a qualified Phase 2B
baseline. A future qualified baseline must replace this hold only after:

1. a complete stable-ID provider export is captured;
2. every included outcome is one-to-one reconciled or explicitly excluded;
3. fees, funding, slippage, and cost treatment are frozen;
4. the sample reaches the configured minimum;
5. the owner approves the replacement artifact; and
6. the Edge report records a non-`UNPINNED` baseline version from that exact
   artifact.

This lock prevents accidental reuse of an incomplete dataset while preserving
the exact evidence needed for the next measurement window.
