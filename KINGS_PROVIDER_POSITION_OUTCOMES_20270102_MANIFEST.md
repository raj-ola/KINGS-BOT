# KINGS Provider Position Outcomes — Integrity Manifest

**Artifact:** `KINGS_PROVIDER_POSITION_OUTCOMES_20270102.jsonl`  
**Rows:** 15  
**SHA-256:** `D08B8B05C640AC5048B131CD5009FF1F9EF77C370A80445942B1AFF926E9030B`  
**Observed:** 2027-01-02T14:29:30+01:00  
**Source:** PEIR `peir:dev`, clean image built from PEIR commit `0297ecf86e40993767b96992525ff59bb5bf6ac8`  
**Database access:** SQLite `mode=ro` with `PRAGMA query_only=ON`  
**Source table:** `provider_position_history`, filtered to `source_bot='KINGS'`  

## Integrity and scope

- JSONL validation: `PASS`.
- Stable `history_id` uniqueness: `PASS` (`15/15`).
- Stable `position_id` presence: `PASS` (`15/15`).
- Provider attribution status: `VERIFIED` on all rows.
- Scope: `POSITION_LEVEL_NOT_FRAGMENT_LEVEL`.
- No PEIR row was inserted, updated, deleted, or rewritten.
- No order, strategy, credential, or runtime trading setting was changed.

This artifact is an immutable evidence snapshot for owner review and isolated
analysis. It is not an exact one-to-one fragment reconciliation and does not
authorize a Phase 2B baseline or recommendation promotion.
