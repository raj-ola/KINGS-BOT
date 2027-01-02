# KINGS Provider Position Outcomes — Read-Only Canonical Export

**Observed:** 2027-01-02T14:29:30+01:00
**Source:** PEIR `/data/peir.sqlite3`, SQLite `mode=ro`, `PRAGMA query_only=ON`
**Scope:** KINGS / BloFin Demo / closed provider position history
**Rows:** 15 stable provider position-history records
**JSONL:** `KINGS_PROVIDER_POSITION_OUTCOMES_20270102.jsonl`

## Disposition

This is the strongest current provider evidence: every row has a stable
provider `history_id`, stable `position_id`, provider close quantity, close
time, fee, and realized P&L, with PEIR attribution status `VERIFIED`.

It is a position-level evidence export, not a fragment-level performance
export. The 23 closed PEIR fragments collapse into 15 provider positions. Seven
provider positions are shared by multiple PEIR fragments, so their aggregate
P&L and fee cannot be assigned to individual fragments without a provider
fill/order allocation record. No pro-rata or inferred allocation was created.

| Check | Result |
|---|---:|
| Stable provider position rows | 15 |
| Closed PEIR fragments | 23 |
| PEIR fragments with row P&L | 15 |
| PEIR fragments with null row P&L | 8 |
| Shared provider positions | 7 |
| Provider fill-history ledger rows | 0 |
| Open reconciliation exceptions after latest sync | 1 |
| Provider-level rows usable as exact fragment outcomes | 0 |

The JSONL preserves provider-level facts and explicitly labels its scope as
`POSITION_LEVEL_NOT_FRAGMENT_LEVEL`. It must not be ingested as 23 confirmed
Edge outcomes or used to declare a profitability result. The Edge engine
remains `baseline_version=UNPINNED` and recommendation promotion remains
disabled.

## Exact open exceptions

1. `AMBIGUOUS_AGGREGATE_CLOSE`: provider order `1000149802304`, provider
   position `1000001307505`, quantity `323.6`, candidate PEIR signals
   `kings:11:g2:r1` and `kings:11:g4:r1`.
2. A current provider position `1000001313178` has no matching PEIR execution
   row in the latest safety check. The provider order is attributed as
   `PEIR_ENTRY` with owner signal `kings:27:g1:r1`, but the corresponding PEIR
   execution record is absent. PEIR correctly reports
   `execution.provider_position_safety_failure` and `/ready` returns `503`.

These exceptions are evidence-protection controls. Closing them requires the
normal PEIR ledger-ingestion path to produce the missing execution record and
a stable provider fill/order export for the aggregate close; writing a
synthetic mapping would corrupt the audit trail.

## Required future export contract

Every future provider/broker adapter must persist and export, at minimum:

- provider account/environment, stable position ID, stable order ID, stable
  fill/trade ID, client order ID, and source bot;
- instrument, direction, contract size, entry/exit quantities and prices;
- fee, funding, realized P&L, timestamps, and pagination/cursor evidence;
- exact PEIR signal/order identity and mapping status;
- one-to-one, aggregate, partial, unmatched, or ambiguous classification;
- raw response hash and immutable capture hash.

The PEIR guardrail now fails closed on missing stable IDs, quantity mismatches,
truncated history, and aggregate ambiguity. This prevents the same defect from
being silently repeated across future bots, exchanges, or brokers.
