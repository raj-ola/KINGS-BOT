# KINGS EDGE REFINER — PEIR ACCEPTANCE GAP REGISTER

**Status:** `PARTIAL — BLOCKED BY PEIR ACCEPTANCE EVIDENCE`  
**Scope:** KINGS Edge Refiner dependency only; read-only evidence review  
**Evidence basis:** Existing PEIR acceptance reports and Phase 1B evidence; no live endpoint, credential, restart, deployment, or runtime change used in this work package  
**Verification date:** 2027-01-01T21:10:47+01:00  

## Verdict

PEIR local core health is evidenced, but formal operational acceptance is not
verified. The latest records distinguish local core verification from later
acceptance gates and explicitly record `OPERATIONAL ACCEPTANCE: OPEN`,
`PASS_WITH_LATER_GATES_BLOCKED`, and `NOT READY for final acceptance`.

The Edge Refiner may therefore complete design and implementation-readiness
work, but must not consume PEIR as an accepted production dependency, activate
the KINGS pilot, deploy the Edge service, or make performance claims under this
package.

## Fresh read-only re-verification

The PEIR Stage 3 local acceptance harness was run at
`2027-01-01T20:16:47+01:00` from the current checkout. All eight disposable
paper-only checks passed: control-database integrity, tenant isolation, token
redaction, read-only scope, expiry behavior, backup/restore, dashboard session
surface, and support persistence. The harness reported zero network calls,
zero email messages, and `provider_demo_execution: BLOCKED_NOT_RUN`.

This closes the local harness sub-gate only. The harness itself returns
`PASS_WITH_LATER_GATES_BLOCKED` and does not close PEIR formal acceptance,
provider evidence, sustained capacity, MFA/security, retention approval, or
independent review.

The handoff recheck found no newer PEIR acceptance decision, independent
review sign-off, clean accepted release, or genuine approved PEIR export. The
current PEIR reports therefore remain the controlling evidence for this gate.

The KINGS Edge implementation was independently exercised only in an isolated
synthetic fixture path: the dedicated image built, preflight passed, and the
disposable service smoke returned authenticated health/report success. This is
pipeline evidence, not PEIR acceptance evidence.

### KINGS implementation evidence added after the PEIR review

| Evidence | Result | Limitation |
|---|---|---|
| Dedicated `Dockerfile.edge` build | PASS; local image digest recorded in master status | Not deployment |
| Targeted Edge tests | PASS; 17 passed, 1 warning | Isolated repository tests |
| Full regression | PASS; 256 passed, 1 warning | Does not prove PEIR acceptance |
| Preflight | PASS against labeled synthetic JSONL | Not a genuine PEIR export |
| Disposable container smoke | PASS; authenticated health/report and 2 synthetic snapshots | No live/source connection |
| Independent engineering review | NOT VERIFIED | External reviewer/sign-off absent |

## Acceptance authority recovered from existing records

The records do not name one complete, final acceptance authority in a single
signed decision. They do establish the following authority chain:

1. The PEIR owner must close the Stage 02S owner decision register; its records
   state that decisions remain `OPEN` until explicitly approved.
2. An independent reviewer must review and sign off the acceptance evidence;
   the final security/recovery report says no current independent reviewer
   sign-off is present.
3. The PEIR owner must accept the resulting release/deployment/rollback package
   before operational acceptance can be declared.

The KINGS Edge Refiner owner approval closes the Edge Refiner Phase 1B package
gate. It does not close PEIR's own formal acceptance gate.

## Requirement-to-evidence matrix

| PEIR acceptance criterion | Status | Existing evidence | Missing evidence / exact closure action |
|---|---|---|---|
| Formal acceptance decision with named authority, date, scope, and release | **NOT VERIFIED** | `PEIR_FULL_SYSTEM_AUDIT_20261231.md` and `PEIR_STAGE_3_LOCAL_ACCEPTANCE_20261231.md` keep operational acceptance open | PEIR owner must issue a dated decision naming the accepted release, scope, environment, and authority; attach independent review sign-off |
| Local process liveness and health | **VERIFIED — LOCAL ONLY** | Stage 2/3 reports record healthy local PEIR and HTTP health success | Historical/local evidence only; no production or remote deployment claim is permitted |
| Stage 3 no-network paper harness | **VERIFIED — LOCAL ONLY** | Fresh run passed all 8 disposable checks; zero network calls; provider Demo execution remained blocked | Does not substitute for provider, capacity, security, or independent-review acceptance |
| PEIR provider route and environment | **PARTIAL** | BloFin Demo route and Demo isolation are evidenced | Formal acceptance must state the accepted provider/environment and its limits; live production remains out of scope |
| Fresh market-observation publisher cycle | **NOT VERIFIED CLOSED** | Stage 3 records a fresh observation follow-up, while the acceptance gate remains open for sustained/current publisher proof | Owner-approved bounded observation window with durable source, freshness, admitted-target, and result evidence |
| Controlled Demo execution window | **PARTIAL** | Historical authorized Demo follow-ups and provider reconciliation exist | Acceptance package must identify the approved window, exact scope, rollback, and independent review; no new window is authorized here |
| Signal/order/trade/lifecycle reconciliation | **PARTIAL** | PEIR ledger and local tests cover identity/idempotency; current Edge evidence has no closed outcome sample | Reconcile one complete approved period from signal through order, fill, lifecycle, position, and close records |
| Protective stop/take-profit lifecycle | **PARTIAL** | Protective bundle and provider attachment evidence exist; 5% break-even and 10% trailing transitions remain unverified | Close threshold, restart, partial-fill, failure, and recovery evidence with provider-confirmed state transitions |
| Failure, restart, and recovery behavior | **PARTIAL** | Local tests cover failure/recovery and reports document bounded recovery behavior | Provide reviewed release, restart evidence, backup/restore evidence, and rollback manifest for the accepted environment |
| Authentication, source identity, nonce/idempotency | **VERIFIED — TESTED CONTROLS** | PEIR reports record source identity, replay protection, duplicate prevention, and authenticated intake tests | Independent acceptance reviewer must include these controls in the signed review |
| Secrets, protected mounts, and least privilege | **PARTIAL** | Protected secret mounts and redaction are evidenced; no secrets were exposed | Complete independent security review and attach release/configuration evidence without secret values |
| Runtime MFA and security review | **OPEN** | Stage 3 and final security report state MFA enrollment/security review remain open | Install protected key, complete owner enrollment, and record security-review sign-off; do not infer from code/tests |
| Dashboard/authenticated history and export boundary | **PARTIAL** | Local dashboard and read-only history tests pass; visual/production limitations remain | Verify accepted release dashboard behavior, history reconciliation, export redaction, and access controls |
| Retention/deletion/export controls | **OPEN** | Customer data boundary says retention/deletion/export schedule remains to be approved | Owner must approve the exact policy and record implementation/evidence; Edge retention remains separate and local |
| Resource limits and capacity | **PARTIAL — LOCAL ONLY** | PEIR resource limits and disposable synthetic load evidence exist | Sustained accepted-environment capacity proof and owner approval; disposable load is not production capacity evidence |
| Release provenance and rollback | **OPEN** | Final security report says working tree is dirty and no current independent reviewer sign-off exists | Build from a clean reviewed commit, record artifact/config hashes, backup, rollback manifest, and post-release health |
| Sustained throughput | **NOT VERIFIED** | Disposable checks are bounded correctness/load evidence only | Run an approved sustained throughput window with resource/error/latency evidence |
| Independent review and sign-off | **NOT VERIFIED** | Final security/recovery report explicitly says no current sign-off is present | Appoint independent reviewer, review full evidence bundle, and retain dated sign-off |
| Final operational acceptance | **OPEN** | Stage 2/3 acceptance statements explicitly keep it open | PEIR owner closes all prerequisite rows and issues the formal acceptance decision |

## Minimum missing evidence

The smallest evidence bundle that can close the formal acceptance gap is:

1. A named acceptance authority and dated PEIR owner decision.
2. Independent review/sign-off against the full acceptance bundle.
3. A clean accepted release with artifact/configuration hashes and rollback
   manifest.
4. The approved bounded provider observation and Demo execution evidence,
   including lifecycle, protection, restart, partial-fill, and recovery paths.
5. Runtime MFA/security-review evidence and approved retention/export controls.
6. Sustained resource/throughput evidence for the accepted local environment.

## Owner/action register

| Gap | Required actor | Required action | Edge Refiner impact |
|---|---|---|---|
| Formal acceptance authority/decision | PEIR owner | Issue signed, dated acceptance decision with scope and release | Keeps Edge activation blocked until present |
| Independent review | Independent reviewer | Review evidence and sign off or list exceptions | No acceptance inference is allowed |
| Provider boundary evidence | PEIR owner/operator under separate approval | Run only the approved bounded Demo/provider window and reconcile results | Edge may use only the resulting approved export |
| Security/MFA/release | PEIR owner/security reviewer | Close MFA, security, clean-release, backup, and rollback evidence | No credentials or runtime changes by Edge Refiner |
| Retention/export policy | PEIR owner | Approve policy and evidence | Edge retains only its separate approved local evidence |

## Explicit non-actions

This register did not repair, restart, redeploy, reconfigure, authenticate to,
or otherwise modify PEIR. It did not use live credentials, place orders, start
ingestion, activate the KINGS pilot, or change any trading bot.
