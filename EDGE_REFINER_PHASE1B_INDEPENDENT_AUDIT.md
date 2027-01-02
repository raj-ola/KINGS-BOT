# EDGE REFINER — PHASE 1B INDEPENDENT AUDIT

**Decision:** `BLOCKED — PEIR DEPENDENCY GATE NOT PASSED`  
**Mode:** Read-only audit and design verification  
**Audit date:** 2027-01-01  
**Last evidence re-verification:** 2027-01-01T18:37:03+01:00  
**Implementation started:** No  
**Deployment or trading changes:** None

## Executive conclusion

PEIR is **verified operational locally** in persistent BloFin Demo mode. The
current local runtime is healthy with `/live`, `/ready`, `/health`, and
`/metrics` returning HTTP 200; its current volume contains 64 Edge snapshots
with 64 unique snapshot identities. All 64 measurement timestamps match a
KINGS scan-run start, but this is identity/timestamp reconciliation rather than
provider outcome verification.
Formal final operational acceptance is still not verified: the latest
acceptance evidence records `PASS_WITH_LATER_GATES_BLOCKED`, open
independent-review and security gates, and `NOT READY for final acceptance`.

The Edge Refiner implementation gate therefore remains closed for this
handoff. No Phase 2 implementation, PEIR modification, bot modification,
deployment, credential change, order, or automatic strategy-change capability
was started in this pass.

KINGS is the strongest conditional pilot candidate once PEIR is formally
accepted and its edge-performance evidence path is populated. It is not an
approved pilot yet.

## 1. PEIR dependency gate

| Required condition | Evidence | Independent result |
|---|---|---|
| Formal PEIR acceptance | `PEIR_FULL_SYSTEM_AUDIT_20261231.md` says PEIR is not yet fully accepted and lists later gates | **FAIL / BLOCKED** |
| Deployed PEIR runtime | Local `peir:dev` container is running, healthy, loopback-bound, and has 0 restarts; no production deployment is claimed | **PASS locally / production NOT VERIFIED** |
| Operational readiness | Current local `/live`, `/ready`, `/health`, and `/metrics` all returned HTTP 200; provider lifecycle and history sync are healthy | **PASS locally** |
| Independent review | `PEIR_FINAL_SECURITY_AND_RECOVERY_REPORT.md` says no current independent reviewer sign-off is present | **OPEN** |
| Edge history available | Current PEIR volume contains 64 `edge_engine_performance` rows with 64 unique snapshot IDs; all timestamps match KINGS scan runs; current rows are bot-attested/paper/not-verified | **PASS for intake / identity reconciliation; blocked for independent verification** |
| Owner decisions closed | `PEIR_STAGE_02S_OWNER_DECISION_REGISTER.md` marks all listed decisions OPEN | **OPEN** |

The live PEIR runtime volume was inspected read-only for verification. Its
`/data/peir.sqlite3` database contains 64 Edge snapshots, 42 execution orders,
1 trade, 71 lifecycle snapshots, 1 market observation, and 68 notification
outbox rows. The separate local checkout database remains a stale/disposable
artifact and is not the authoritative runtime ledger.

## 1A. PEIR acceptance evidence matrix

The matrix below distinguishes current local operational evidence from formal
acceptance and independently verified performance evidence. Runtime checks were
read-only and scoped to the existing local Demo environment at
`2027-01-01T18:37:03+01:00`.

| Acceptance area | Status | Evidence and scope | Gap / next action |
|---|---|---|---|
| Formal acceptance decision, date, scope, authority | **NOT VERIFIED** | `PEIR_FULL_SYSTEM_AUDIT_20261231.md` records `PASS_WITH_LATER_GATES_BLOCKED`; `PEIR_FINAL_SECURITY_AND_RECOVERY_REPORT.md` says `NOT READY for final acceptance` | Obtain a current formal acceptance decision and independent sign-off; owner approval in chat is not a substitute for the PEIR acceptance record |
| Current health and stability | **VERIFIED — LOCAL ONLY** | Existing local runtime healthy; `/live`, `/ready`, `/health`, `/metrics` returned 200; ready state true; 0 observed restarts | No production or customer-operational claim is made |
| KINGS connectivity | **VERIFIED — LOCAL ONLY** | KINGS health 200; PEIR state `CONNECTED`, `endpoint_ready=true`, `edge_published=18`, consecutive failures 0 in the read-only check | Preserve the existing authenticated boundary and independently verify the accepted release before any future activation |
| Market observation | **PARTIAL** | One current market observation is present; latest acceptance material leaves fresh/sustained provider observation as an open later gate | Run the separately approved provider observation window and retain evidence |
| Lifecycle publishing | **PARTIAL** | 71 lifecycle rows are present and persisted | Intake is evidenced, but lifecycle-to-outcome completeness is not independently verified |
| Signal, order, fill, cancellation, position, and closed-trade reconciliation | **PARTIAL** | 42 orders and 1 open trade are present; no closed trade, exit, quantity, or realized P&L is present in the current trade row | Reconcile a complete measurement period to immutable PEIR/provider records |
| Duplicate, idempotency, and replay handling | **VERIFIED — CONTRACT/RECORD LEVEL** | 64 unique snapshot IDs in the current ledger; existing acceptance/test evidence covers idempotency and conflict handling | Retain replay evidence in the accepted release package |
| Protective stop and take-profit lifecycle | **PARTIAL** | Protection-audit records exist, but latest PEIR evidence does not prove all breakeven, trailing, restart, partial-fill, and recovery transitions against provider outcomes | Close provider-boundary proof and reconcile protection events to trades |
| Dashboard refresh and trade-history reconciliation | **PARTIAL** | Local dashboard/history behavior is covered by existing test evidence | Current independent acceptance and live/customer refresh proof remain open |
| Telegram/notification delivery | **PARTIAL** | 68 notification outbox rows are present; historical delivery checks exist, but current end-to-end attribution is not independently closed | Reconcile notification IDs, delivery outcomes, and source events for the accepted window |
| Edge performance endpoint and snapshot data | **VERIFIED — INTAKE ONLY** | Authenticated Edge intake persisted 64 rows with 64 unique IDs; records are bot-attested/paper/not-verified | Add mandatory period, dataset, outcome, and independent-verification provenance before analysis |
| Security, authentication, access, and secret handling | **PARTIAL** | Authenticated internal intake, protected runtime mounts, and existing security tests are evidenced | Independent security review, MFA, clean release provenance, and acceptance sign-off remain open |
| Resource limits and current resource evidence | **VERIFIED — LOCAL SAMPLE ONLY** | Existing local resource sample and health checks are recorded in prior evidence; no new host allocation was made | Approve and verify bounded limits, retention, backup, and restart behavior for any future deployment |
| Regression, integration, and acceptance tests | **VERIFIED — TESTED EVIDENCE, NOT ACCEPTANCE** | Existing PEIR report records 327 passed/1 skipped; focused Edge evidence records 37 passed/1 warning | Tests do not close the independent acceptance or outcome-reconciliation gates |
| Outstanding defects and risks | **OPEN / NOT VERIFIED CLOSED** | Independent review, provider outcome reconciliation, owner decision register, MFA/security review, and sustained observation remain open in latest PEIR reports | Close each item with dated evidence and preserve the audit trail |

## 2. PEIR findings that remain outstanding

The latest PEIR reports leave these dependencies open:

1. Provider-boundary proof for 5% breakeven, 10% trailing, restart, partial
   fills, and failure/recovery remains incomplete.
2. Runtime MFA enrollment and security review are incomplete.
3. Customer Demo cohort, retention/deletion/export controls, email controls,
   quota approval, and independent review remain open.
4. Customer live execution remains blocked, which is appropriate.
5. PEIR release provenance is not clean: the checked-out PEIR branch has a
   dirty working tree and untracked files, while the acceptance report says no
   release commit is claimed.
6. KINGS runtime snapshots are now arriving, but the latest 64 records are
   `BOT_ATTESTED` and `NOT_VERIFIED`; they are not independent profitability
   evidence.
7. The available edge intake is explicitly `BOT_ATTESTED`; it is not
   independently verified profitability evidence.

## 3. Existing Edge Refiner work reviewed

Reviewed the current KINGS Edge Refiner worktree and prior discovery material:

- `EDGE_REFINER_DEVELOPMENT_SEQUENCE_CLEAN.md`
- `EDGE_REFINER_INTERFACE.md`
- `EDGE_REFINER_GAP_REPORT.md`
- `kings-edge-refiner-access-audit.md`
- `EDGE_REFINER_RUNBOOK.md`
- Current `kings/edge_refiner.py`, `kings/edge_worker.py`,
  `kings/edge_service.py`, `scripts/edge_preflight.py`, and related tests

Confirmed requirements:

- One isolated Edge Refiner per bot.
- Observation-only operation; no strategy, risk, credential, deployment, or
  execution writes.
- Read-only source ingestion and a separate evidence store.
- Long and short analysis kept separate.
- Missing, stale, or incomplete inputs reported as unavailable or insufficient,
  never inferred.
- Versioned proposals remain `PENDING_HUMAN` until explicit owner approval.
- Paper, replay, staging, and live evidence remain separate.
- SHARK remains independent and must not share Edge state or communicate with
  KINGS or any other bot.

Unresolved assumptions:

- PEIR's bot-attested snapshot is not yet an independent source of truth.
- No approved contract currently binds an Edge snapshot to PEIR-confirmed
  execution rows, provider fills, costs, or an immutable measurement dataset.
- No evidence establishes enough closed outcomes for calibration or objective
  improvement measurement.
- A recommendation version, approval record, validation result, and rollback
  reference are not yet a single durable governance chain.

## 4. Architecture audit

| Capability | Current evidence | Audit result |
|---|---|---|
| Receive bot performance | PEIR has authenticated `POST /v1/edge-performance`; 64 rows are persisted with unique snapshot identities and matching KINGS scan starts | **Operationally evidenced** |
| Correct bot attribution | Per-bot HMAC authentication, source allowlist, `(source_bot, snapshot_id)` idempotency | **Partially verified**; runtime KINGS snapshots are present |
| Instrument attribution | KINGS lifecycle/source records contain approved symbols; the PEIR Edge snapshot schema does not carry an instrument field | **Gap for independent snapshot analysis** |
| Attribute to strategy/version | `edge_id`, `edge_version`, optional `strategy_ref` and Git metadata | **Partially verified**; strategy identity and dataset identity are not mandatory |
| Configuration version | No configuration-version field is present in the current Edge snapshot | **Gap** |
| Evaluate outcomes | Snapshot accepts P&L, win rate, drawdown, and profit factor | **Not independently verified**; values are bot-attested |
| Detect strengths/weaknesses | KINGS Edge Refiner can summarize source events | **Not sufficient for performance conclusions**; no confirmed/paper outcomes |
| Detect deterioration/drift | PEIR stores 64 rows, but no independent baseline or outcome-verified series exists | **Not verified** |
| Generate recommendations | KINGS has non-executable proposal primitives | **Implemented locally, not PEIR-integrated** |
| Version recommendations | Edge and Git version fields exist; recommendation entity/approval chain does not | **Gap** |
| Complete audit trail | PEIR row persistence and idempotency exist | **Incomplete for independent evidence, approvals, experiments, and rollback** |

## 5. Genuine versus attested evidence

The architecture must distinguish these states in every report:

- **BOT_ATTESTED:** a bot submitted a snapshot through authenticated PEIR
  intake. This proves source authentication and schema acceptance, not that the
  reported P&L or fills match provider records.
- **PEIR_RECORDED:** PEIR durably stored the submitted snapshot and preserved
  idempotency/conflict behavior. This is still not independent verification.
- **INDEPENDENTLY_VERIFIED:** a separate verifier reconciled the measurement
  period, signal identities, execution outcomes, provider-confirmed fills,
  fees, funding, slippage, and costs against immutable source records.
- **INSUFFICIENT_EVIDENCE:** required fields or outcome coverage are missing,
  stale, conflicting, or below the approved sample requirement.

The current PEIR evidence reaches the operational intake and durable-record
layer. It does not yet reach `INDEPENDENTLY_VERIFIED` for Edge Refiner use.

## 6. Safety and isolation result

The proposed architecture is safe enough to proceed to a future design gate
only if the following remain mandatory:

- Edge Refiner consumes a read-only PEIR projection or export and never receives
  provider credentials, exchange keys, Telegram tokens, or bot execution
  credentials.
- Each bot has its own container, evidence database, report path, baseline,
  recommendation namespace, and approval history.
- No Edge container can query another Edge container or another bot's state.
- PEIR is a bounded authenticated intake boundary, not a shared Edge state
  store and not an approval authority.
- All recommendations are advisory and cannot reach strategy, risk, config,
  deployment, or execution paths.
- Any future dashboard is authenticated, internal-only, read-only, and redacts
  secrets and account identifiers.

## 7. Audit decision

**NO-GO for Phase 2 implementation in this handoff.** The correct boundary is
to preserve the current KINGS observation-only service and wait for formal PEIR
acceptance plus a verified data handoff. This report does not authorize
implementation, pilot activation, deployment, strategy changes, or live/paper
orders.

## Current handoff boundary

Prior local Phase 2A artifacts exist from an earlier conversation, but they
were not advanced, deployed, or relied upon as acceptance evidence in this
pass. This consolidated Phase 1B handoff stops before Phase 2 and leaves all
implementation and deployment gates unchanged.

