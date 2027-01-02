# KINGS Edge Refiner — Full System Audit

**Observed:** 2027-01-02T11:25:00+01:00
**Scope:** KINGS Edge Refiner, KINGS local runtime, PEIR local runtime, PEIR
data volume, release artifacts, and recovery backups  
**Bot scope:** KINGS only; other bots remain paused and disconnected

## Executive result

The approved PEIR runtime replacement is complete and locally healthy. The
verified `peir:netting-fix-20270102` image is running as `peir:dev`; its source
hash matches the audited checkout, `/live`, `/ready`, and `/health` return 200,
and the KINGS residual row is `OPEN` with provider lookup `VERIFIED`.

The KINGS Edge implementation is fully tested and its fresh image builds, but
the Edge pilot was not activated. The system is therefore not fully operational
for Edge baseline/recommendation work: historical provider outcomes remain
unreconciled and PEIR formal acceptance remains unverified.

## Verification matrix

| Area | Result | Evidence |
|---|---|---|
| KINGS Edge regression | PASS | `262 passed, 1 warning` with isolated writable test temp |
| PEIR regression | PASS | `339 passed, 1 skipped` with isolated writable test temp |
| KINGS Edge static checks | PASS | `compileall=0`, `pip check=0`, `git diff --check=0` |
| Genuine PEIR export preflight | PASS | 71-row owner-approved JSONL export; approved 5-minute/single-flight/read-only contract |
| KINGS Edge artifact | PASS | `kings-edge:full-audit-20270102`, manifest `sha256:1793a951cacfbf35c6609bb60b186542ef73d8d257ee2b40976f96d08c49d67` |
| PEIR image/source parity | PASS | Committed runtime source SHA-256 `9DD19B5E88B23701D207DA0C987B4203B7EB63F0C4EB9B9AF3160E1B27FA9DB6` |
| PEIR service readiness | PASS | `/live`, `/ready`, `/health` all HTTP 200 |
| Process/zombie sweep | PASS | One init and one application process in each KINGS/PEIR container; no duplicate container instance |
| Resource sweep | PASS — local sample | Both containers healthy; no crash loop observed; target-specific sustained capacity remains unproven |
| Read-only ledger audit | PASS — access mode | SQLite opened with `mode=ro` and `PRAGMA query_only=ON` |
| Outcome reconciliation | BLOCKED | 21 closed fragments; 13 P&L values; 8 null; 6 unmatched activity rows; duplicate/scale-mismatched joins |
| Backup | PASS — local | Primary and secondary local copies, PEIR volume archive, rollback image archive, SHA-256 manifest |

## Live PEIR ledger findings

- KINGS execution rows: `45`.
- Closed filled rows: `21`.
- Closed rows with provider P&L: `13`.
- Closed rows with null provider P&L: `8`.
- Active/unknown rows: `1`; the residual row is `OPEN`, provider amount `5.2`,
  and lookup status `VERIFIED`.
- Provider sync status: `HEALTHY`; 53 orders seen, 39 fills seen, 13 position
  histories mapped, 6 unmatched orders, 28 unmatched fills, and 6 unmatched
  activity rows.

The 21 closed fragments cannot yet be treated as an exact provider outcome
sample because provider identities are duplicated, quantities are scaled or
fragmented, stable position IDs are absent from the visible provider capture,
and eight PEIR P&L fields are null. No frozen baseline or profitability claim is
authorized.

## Change and deployment boundary

- PEIR was replaced locally through Compose with the approved corrected image.
- Only the `peir` service was recreated; KINGS and other services were not
  restarted.
- No orders were placed, modified, or closed.
- No credentials, strategies, risk settings, or historical PEIR rows were
  changed.
- KINGS Edge was rebuilt but not started or activated.
- Unrelated dirty PEIR UI/auth/runtime work remains outside the verified
  netting-fix release and was not committed or pushed as part of this audit.

## Remaining gates to full operational readiness

1. Exact one-to-one provider reconciliation for all closed KINGS outcomes,
   including stable IDs, quantities, fees, funding, close times, and realized
   P&L.
2. Formal PEIR operational acceptance and independent sign-off against the
   verified running release.
3. KINGS Edge approved activation/deployment, followed by target-specific
   sustained-capacity, restart, backup/restore, and monitoring evidence.
4. A frozen Phase 2B baseline window with sample sufficiency, cost treatment,
   out-of-sample policy, and stop conditions.
5. Encrypted off-device or offline backup copy; the local PEIR volume restore
   drill passed SQLite `integrity_check=ok`, but backup protection is still
   local to this host.
6. Separate review/decision for the unrelated dirty PEIR worktree changes.

## Verdict

PEIR local runtime readiness: **PASS — local, paper/Demo, safety-gated**.  
KINGS Edge implementation readiness: **PASS — tested artifact, not activated**.  
Full Edge operational readiness: **NOT READY — historical reconciliation,
formal acceptance, activation, and baseline gates remain open**.

## Final audit addendum — 2027-01-02T11:25+01:00

The earlier matrix is retained as the historical audit record. The final
read-only sweep supersedes its stale pre-replacement counts as follows:

| Check | Final evidence | Result |
|---|---|---|
| Pushed source | PEIR `57dd061` on the remote branch; KINGS implementation/evidence release `7cedf15` on the remote branch, with later documentation-only commits | PASS |
| Running PEIR artifact | `peir:dev` image `sha256:e67ced823f2afe206a8628e2acafe8f035f01fff39ea211ba96dd90d4525e3b4`; source-tree hash `5e0bb7b0f3348e08c1158e3f79da14cd925c3c279d791fcbd826bb100b55c965` matches checkout | PASS |
| PEIR endpoints/health | `/live`, `/ready`, `/health` HTTP 200; Docker health `healthy` | PASS |
| Provider synchronization | `HEALTHY`; 53 orders; 0 unmatched orders; 0 PEIR-unmatched actions; 0 external-unowned activity | PASS |
| KINGS runtime | `kings:local` healthy; not restarted during this work | PASS |
| Edge runtime | No Edge container started or activated | INTENTIONAL GATE |
| PEIR ledger | 45 KINGS execution rows; 21 closed; 14 with provider P&L; 7 null; one provider residual remains `OPEN` with lookup `VERIFIED` | PARTIAL |
| Exact outcome reconciliation | Duplicate provider identities, missing fragment-level P&L, and 25 intentionally unattributed fills remain | BLOCKED |
| Regression | KINGS `262 passed, 1 warning`; PEIR `343 passed, 1 skipped` | PASS |
| Backup | Primary and secondary local backup sets created with volume/image archives and SHA-256 manifest | PASS — local only |

The final PEIR source changes add exact client-order matching, quantity-bounded
operator-close attribution, durable provider accounting, and paginated-history
backfill. They prevent future silent ownership guesses and keep unresolved
provider fills visible. They do not manufacture P&L for historical fragments
where the provider evidence cannot support a deterministic allocation.

The final verdict remains: PEIR local service readiness is verified, the KINGS
Edge artifact is tested and pushed, and full Edge operational readiness is not
verified. Formal PEIR acceptance, exact closed-outcome reconciliation, Edge
activation/deployment evidence, a frozen Phase 2B baseline, and off-device
backup evidence remain open.
