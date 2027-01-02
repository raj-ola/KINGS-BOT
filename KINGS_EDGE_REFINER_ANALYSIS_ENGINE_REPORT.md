# KINGS Edge Refiner — Analysis Engine Report

**Status:** `IMPLEMENTED — ADVISORY ONLY`

The analysis pipeline is deterministic and versioned. It separates lifecycle
counts, provider health/freshness, alert/runtime health, long/short dimensions,
paper outcomes and confirmed outcomes. It emits explicit insufficiency rather
than turning missing evidence into a weakness or a performance claim.

Proposal records include the evidence window, dataset IDs/hashes, evidence
fingerprint, observed weakness, supporting metrics, validation plan, leakage
checks, risks, rollback plan, review/expiry dates and `PENDING_HUMAN` approval
state.

No proposal is automatically promoted, and no analysis path writes KINGS
strategy/configuration/risk/execution state or places/manages orders.

Current analytical conclusion: no performance conclusion is available because
valid closed-outcome evidence is absent.
