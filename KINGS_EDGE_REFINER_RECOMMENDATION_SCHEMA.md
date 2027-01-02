# KINGS Edge Refiner — Recommendation Schema

Every proposal is versioned and must carry:

- KINGS engine identity and refiner/proposal/baseline versions;
- evidence window, dataset IDs, dataset hashes and evidence fingerprint;
- observed weakness and supporting metrics;
- proposed change and affected component;
- expected impact stated as a hypothesis, never a guarantee;
- validation plan, leakage checks and risks;
- reversible rollback plan;
- creation, review and expiry dates;
- approval state: `PENDING_HUMAN`, `APPROVED`, `REJECTED` or `EXPIRED`.

Allowed analytical states are `CANDIDATE`, `INSUFFICIENT_DATA`, `INCONCLUSIVE`,
`REJECTED`, `VALIDATED_FOR_OWNER_REVIEW` and `INVALIDATED`. The current engine
does not automatically authorize any state transition or apply any change.
