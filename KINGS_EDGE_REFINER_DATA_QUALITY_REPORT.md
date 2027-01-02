# KINGS Edge Refiner — Data Quality Report

**Status:** `VALIDATION IMPLEMENTED — CURRENT PERFORMANCE DATA INSUFFICIENT`

## Quality rules

- Source bot must be `KINGS`.
- Snapshot IDs, Edge IDs and version fields are retained for lineage.
- Timestamps must be timezone-aware ISO-8601 values.
- Period end cannot precede period start.
- Sample and closed-trade counts are non-negative; closed trades cannot exceed
  sample count.
- Provenance is allowlisted and remains explicit (`BOT_ATTESTED`,
  `PEIR_RECORDED`, `INDEPENDENTLY_VERIFIED` or `UNVERIFIED`).
- Missing periods, artifacts, baselines, instruments, directions, timeframes or
  outcomes are retained as warnings/insufficient evidence, never inferred.

## Safe states

Records may be accepted structurally while remaining
`INSUFFICIENT_EVIDENCE`. Structural failures are `INVALID` and remain in the
validation/audit trail without being treated as valid performance evidence.

## Current limitation

The current KINGS sample contains snapshots but no independently reconciled
closed outcomes or realized P&L. Therefore no win rate, expectancy, profit
factor, calibration or strategy-effectiveness claim is made.
