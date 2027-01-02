# KINGS EDGE REFINER — THREAT MODEL

**Status:** Threat model complete; runtime implementation/activation not authorized here  
**Asset owner:** KINGS Edge Refiner owner, with PEIR as an external evidence dependency  
**Trust model:** Treat exports, records, provider fields, and generated content as untrusted until validated

## 1. Protected assets

- KINGS strategy/configuration/risk/execution state.
- PEIR ledger integrity and source-attributed evidence.
- KINGS Edge evidence, hashes, reports, recommendations, and approval history.
- Exchange/broker/Telegram/PEIR credentials and account identifiers.
- Dataset provenance, closed-outcome evidence, and reproducibility.
- Resource availability and service availability.

## 2. Trust boundaries

| Boundary | Trust assumption | Required control |
|---|---|---|
| PEIR export -> Edge collector | File may be stale, malformed, poisoned, replayed, or incomplete | Read-only mount, size/format/schema checks, hash, provenance, freshness, fail-closed classification |
| KINGS source -> one-shot diagnostic adapter | Source may contain partial or unexpected rows | SQLite `mode=ro`, `query_only`, allowlisted tables/fields, no source writes |
| Edge process -> evidence volume | Edge owns writes only to its isolated volume | Separate mount, least-privilege user, bounded retention, atomic reports |
| Edge report -> owner | Report may be misread as performance proof | Explicit provenance, limitations, no-profitability flag, human approval state |
| Service -> local operator | Requests may be unauthenticated or abusive | Internal bind, authentication where required, read-only routes, bounded payloads |
| Edge -> KINGS/PEIR runtime | No trust or write authority is granted | No client/import/write path; negative tests and mount policy |

## 3. Threat register

| ID | Threat | Impact | Mitigation | Residual status |
|---|---|---|---|---|
| T-001 | Export contains non-KINGS source attribution | Cross-bot contamination or false pilot evidence | Strict `source_bot=KINGS`; reject and audit | **Controlled; test required in accepted release** |
| T-002 | Replay of identical snapshot | Duplicate metrics or inflated counts | Stable identity, raw hash, deterministic cursor, `DUPLICATE` audit | **Controlled/tested locally** |
| T-003 | Same identity with changed content | Evidence tampering or silent overwrite | `CONFLICT` classification; first record immutable | **Controlled/tested locally** |
| T-004 | Malformed/oversized JSON/JSONL | Crash, resource exhaustion, parser abuse | Extension/size/schema validation; fail closed; bounded worker | **Controlled/tested locally** |
| T-005 | Stale or out-of-order data | Invalid freshness/latency conclusions | UTC timestamps, source cursor, freshness checks, explicit insufficiency | **Design complete; live export required** |
| T-006 | Missing outcome/cost fields | False profitability/P&L claims | Missingness is unavailable/insufficient, never zero; performance gate blocked | **Controlled** |
| T-007 | Bot-attested values treated as independent truth | Misleading strategy conclusions | Provenance state required in every row/report; independent reconciliation gate | **Controlled; owner/reviewer must enforce** |
| T-008 | Unauthorized Edge write to KINGS/PEIR | Strategy mutation, orders, or ledger corruption | No write clients/imports, read-only source mounts, negative tests | **Design pass; deployment evidence required** |
| T-009 | Credential exposure through env/logs/report | Account compromise | No exchange/provider credentials, redaction, allowlisted config, secret scan | **Design pass; release review required** |
| T-010 | Cross-bot state/network access | Isolation failure | KINGS-only storage/report namespace, no Edge-to-Edge path, network policy | **Design pass; isolation test required** |
| T-011 | Automatic recommendation promotion | Unreviewed strategy change | Proposal is non-executable and `PENDING_HUMAN`; no promotion API | **Controlled** |
| T-012 | Dashboard/report unauthorized access | Evidence disclosure or manipulation | Internal/read-only routes, auth, no mutation endpoints | **Partial; deployment/auth evidence required** |
| T-013 | Evidence deletion or unbounded growth | Loss of auditability or resource exhaustion | Explicit 30-day retention, append-only run/audit records within window, backup policy | **Design pass; retention test required** |
| T-014 | Duplicate scheduler/overlap | Backlog, duplicate work, inconsistent reports | Single-flight lock, bounded interval, overlap skip, one worker | **Controlled/tested locally** |
| T-015 | Worker crash/retry storm | Resource exhaustion or silent data loss | Bounded timeout, failure record, next-pass wait, readiness degradation | **Design pass; resilience test required** |
| T-016 | Dirty/unreviewed artifact deployed | Supply-chain/config drift | Clean reviewed commit, artifact/config hashes, preflight, rollback manifest | **OPEN — PEIR/release gate** |
| T-017 | Report hash/dataset mismatch | Irreproducible findings | Raw/dataset/report hashes and frozen export requirements | **Design pass; export rerun test required** |
| T-018 | Log/screenshot leaks sensitive values | Credential/privacy exposure | Redaction and no-secret logging contract | **Controlled; release scan required** |
| T-019 | Provider/order record falsely mapped to trade outcome | Invalid P&L/calibration | Separate identities and provider-confirmed close requirement | **BLOCKED — no closed sample** |
| T-020 | Operator bypasses approval gate | Unauthorized activation/change | Explicit approval records, runbook stop conditions, readiness verdict | **OPEN — governance dependent** |

## 4. Abuse and failure cases

The engine must remain safe under missing export, partial file, invalid JSON,
duplicate rows, conflicting rows, stale timestamps, wrong bot identity,
unapproved symbol/direction, unavailable provider fields, evidence DB failure,
report write failure, worker timeout, restart, and disk pressure. The safe
result is a recorded failure/degraded state and no change to KINGS or PEIR.

## 5. Security acceptance tests

Before activation, run and retain evidence for:

- source/export read-only enforcement;
- non-KINGS attribution rejection;
- malformed/oversized/empty export rejection;
- duplicate/conflict/replay behavior;
- path/mount isolation and no-write attempts;
- secret/log/report redaction;
- unauthenticated/unauthorized route behavior;
- single-flight overlap and timeout behavior;
- retention cutoff and recovery of the evidence database;
- no order/strategy/config/risk mutation through imports, routes, or proposals;
- report reproducibility and hash stability.

## 6. Residual risk decision

The design controls the principal Edge-specific risks, but residual PEIR
acceptance, release provenance, independent review, and outcome-reconciliation
risks are material. The Edge Refiner is not implementation-ready for runtime
activation until those risks are closed through the PEIR acceptance package and
the required owner decisions.

## 7. Stage 08 verification update — 2027-01-02

The focused Stage 08 security/resilience suite passed `27 passed, 1 warning`.
The approved Edge AST/dependency scan found no forbidden network/order/credential
imports or write/shell/process calls. Local tests verified source query-only
behavior, source-byte preservation, append-only/conflict handling, retention,
failure recording, restart reuse, single-flight overlap, authentication, and
degraded readiness.

The development PEIR file itself grants the local user `FullControl`; this is
not treated as OS-level read-only proof. The adapter-level `mode=ro` and
`PRAGMA query_only=ON` controls passed, and target deployment must add a
read-only source mount. A one-shot synthetic run measured 194.485 ms wall time,
78.125 ms CPU time, 52,483 bytes peak Python heap, and 54,277 bytes temporary
storage. It is not sustained capacity evidence.

The current residual-risk register is
`KINGS_EDGE_REFINER_RESIDUAL_RISK_REGISTER.md`. No Critical/High Edge security
or resilience implementation defect remains; PEIR acceptance, independent
review, target recovery/capacity, and closed-outcome evidence remain open.

## Stage 09 independent implementation audit update — 2027-01-02T02:00:00+01:00

The separate Stage 09 reviewer identified five local findings. Unsupported
contract versions/scopes and invalid-export readiness were High findings; mixed
paper/confirmed metrics, cooperative timeout handling, and direct dependency or
base-image pinning were Medium findings. All five were corrected in the KINGS
Edge implementation and regression-tested. The independent re-review reported
no remaining local Critical/High finding.

The residual control boundary is now explicit: cancellation is cooperative and
the Linux/amd64 transitive dependency lock plus rebuilt local artifact are
verified. PEIR formal acceptance, genuine export provenance, closed-outcome
reconciliation, target read-only mount, sustained capacity, and target recovery
remain operational or governance evidence gates.
