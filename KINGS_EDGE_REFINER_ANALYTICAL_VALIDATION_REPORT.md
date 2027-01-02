# KINGS Edge Refiner — Analytical Validation Report

**Verdict:** `BLOCKED — INSUFFICIENT VALID OUTCOME DATA`

Pipeline calculations and report reproducibility are tested. Analytical
performance validation is not complete because the available Phase 1B evidence
contains Edge snapshots and lifecycle/order/notification counts, not a valid
independently reconciled closed-trade outcome sample with realized P&L, costs,
funding and closure reasons.

The synthetic fixture used for pipeline smoke is deliberately excluded from
performance analysis. No win rate, expectancy, profit factor, drawdown,
calibration, improvement or profitability claim is made.

Future validation must use an owner-approved frozen baseline, chronological
train/evaluation split, untouched out-of-sample period, cost-aware realized
outcomes, instrument/direction/regime breakdowns, leakage checks, ablation and
reproducible input/version hashes. Any sample sufficiency rule requires owner
approval; this package does not invent one.
