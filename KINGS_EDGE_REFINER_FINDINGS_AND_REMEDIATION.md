# KINGS Edge Refiner — Findings and Remediation

| ID | Severity | Finding | Resolution | State |
|---|---|---|---|---|
| ER-001 | HIGH | Dedicated image defaulted to the KINGS app/8080 contract instead of the Edge service | Added `Dockerfile.edge`, Edge entrypoint, 8081 command/healthcheck | CLOSED — retested |
| ER-002 | HIGH | Readiness/report endpoints had no authenticated internal interface | Added protected bearer-token checks; added negative/positive tests | CLOSED — retested |
| ER-003 | MEDIUM | Code defaults pointed at legacy `/data` paths while the approved Edge volumes are `/peir-export` and `/edge-data` | Aligned code defaults and smoke-tested mounted fixture | CLOSED — retested |
| ER-004 | MEDIUM | Documentation described recurring KINGS SQLite ingestion | Aligned recurring docs with PEIR-export-only operation; retained one-shot adapter as explicitly non-recurring | CLOSED |
| ER-005 | HIGH | PEIR formal acceptance and independent sign-off are absent | Requires PEIR owner/reviewer action outside this repository | OPEN — approval blocker |
| ER-006 | HIGH | No independently reconciled closed-outcome/P&L sample | Requires genuine accepted export and outcome records | OPEN — data blocker |

No automatic strategy, risk, configuration, execution or order change was made.
