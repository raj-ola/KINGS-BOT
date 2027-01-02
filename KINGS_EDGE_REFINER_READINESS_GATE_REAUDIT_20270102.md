# KINGS Edge Refiner — Full-Readiness Gate Re-Audit

**Observed:** 2027-01-02T14:10:04+01:00  
**Scope:** KINGS Edge only; local Docker; read-only PEIR evidence  
**Verdict:** `PARTIAL — BOUNDED EDGE ACTIVATION VERIFIED; FULL READINESS REMAINS OPEN`

## Gate disposition

| Gate | Current result | Evidence | Remaining action |
|---|---|---|---|
| Exact provider reconciliation | **OPEN** | Live PEIR read-only query: 21 closed KINGS fragments, 14 row-level P&L values, 7 null values; 13 provider position-history groups with stable IDs | Obtain a provider export with fill-level IDs and unambiguous close/P&L ownership, or an owner-approved PEIR reconciliation artifact. Do not split aggregate P&L by assumption. |
| PEIR operational acceptance | **CURRENT LOCAL EVIDENCE PASS; FORMAL DECISION OPEN** | PEIR `HEAD=304a406` matches origin, but the checkout currently has two uncommitted dashboard-only files. The running `peir:dev` image was rebuilt from a clean archive of `304a406` and is `sha256:9887556f4dedb1b58ac0a1dfe6f518cf881d53cacb594794d1e2d1d6c0a3229d`; clean-archive source hashes match inside the running container; `/live`, `/ready`, `/health` returned 200; `343 passed, 1 skipped` on the clean commit | PEIR owner must issue a dated formal acceptance decision naming this release, environment, scope, and authority. Existing owner record remains conditional and is not silently upgraded. |
| Edge activation and monitoring | **BOUNDED LOCAL PASS** | Correct dedicated Edge image is running as `kings-edge`; image digest `sha256:da1ae260597fe47d0661f62f7657ab55707099b177d60ac44453ef4b8a8ae171`; network `none`; read-only root; PEIR export mount `RW=false`; Edge data mount `RW=true`; restart count `0`; 4 readiness checks stayed `OK` | Production/sustained-capacity evidence remains separate. No automatic recommendation or strategy change is enabled. |
| Phase 2B baseline | **OPEN** | Edge ingested all 71 approved export rows, but report is `baseline_version=UNPINNED`, `confirmed_outcome_count=0`, `paper_outcome_count=0`, and `automatic_recommendations=false` | Freeze a baseline only after exact provider reconciliation, approved window/cost rules, and explicit owner approval. |
| Backup | **OPEN** | Two verified local copies exist and the local restore drill passed previously; only the C: host volume is available in this session | Copy the portable backup to an encrypted off-device or offline target and verify restoration there. |

## Provider reconciliation finding

The live PEIR database was queried read-only with SQLite `mode=ro`. Stable
provider IDs are present in `provider_order_history` and
`provider_position_history`, but they do not create a one-to-one fragment
mapping by themselves. At least these ambiguity classes remain:

- Two KINGS fragments share one provider position and one aggregate close/P&L;
  the provider close quantity is allocated across the pair, but the provider
  did not provide a per-fragment P&L split.
- A second duplicated position identity has an aggregate close attributed to
  one fragment while the position-history P&L remains group-level.
- At least one provider order's position ID does not agree with the PEIR
  fragment's stored position identity, so using the order's P&L as a fragment
  P&L would be an unsupported correction.

The seven null PEIR P&L rows therefore remain correctly unfilled. Aggregate
provider totals are evidence of provider activity, not exact fragment outcomes.

## Artifact correction

The prior `kings-edge:full-audit-20270102` tag was discovered to reference a
KINGS application image (`kings.app:app`) rather than the dedicated Edge
service. That unused image was removed. The tag now points to the rebuilt,
verified Edge image whose entrypoint is `kings.edge_service:app`; the image
contains only the dedicated Edge modules, preflight script, README/config
examples, and hash-locked Edge dependencies.

## Current safety result

The active Edge container is advisory and observation-only. It has no PEIR
write path, order client, strategy writer, credential mount, or automatic
recommendation path. Its first successful run accepted all 71 approved export
records and created 71 audit rows, one refiner run, 71 snapshots, and zero
proposal rows. The export volume is read-only and the evidence volume is
separate. The service remains local Docker only with a five-minute interval
and 30-day retention configuration.

Full operational readiness remains `NOT READY` until the provider mapping,
formal PEIR decision, frozen baseline, and independent backup target are
closed with evidence.
