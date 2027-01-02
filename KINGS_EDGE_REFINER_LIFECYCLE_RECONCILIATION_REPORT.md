# KINGS Edge Refiner — Lifecycle Reconciliation Report

**Status:** `PIPELINE CAPABILITY VERIFIED — OUTCOME RECONCILIATION BLOCKED`

The Edge store preserves event IDs, source IDs, lifecycle fields, outcome
fields, timestamps, dataset IDs and raw payloads in a separate append-only
evidence database. Restart and duplicate tests prove that re-reading the same
export does not duplicate PEIR snapshot rows and that conflicts are auditable.

Future closed-outcome reconciliation requires, for each trade, a stable trade
ID; instrument and side; entry and exit timestamps/prices; quantity; fees;
funding; realized P&L; strategy/configuration version; and closure reason.

No current report converts the Phase 1B counts of orders, lifecycle rows or
notifications into closed outcomes or profitability. The current performance
reconciliation state is `INSUFFICIENT_DATA`.
