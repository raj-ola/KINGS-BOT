# PEIR Netting Fix — Artifact Verification Record

**Observed:** 2027-01-02T10:08:38+01:00  
**Scope:** KINGS/BloFin Demo safety reconciliation only  
**Mode:** Local source and image verification; no runtime replacement

## Defect control

The PEIR source checkout contains the verified net-position residual control in
`peir/blofin_execution.py`. It only attributes a smaller provider net position
when one matching `EXTERNAL_OFFSET_RESOLVED` activity proves the residual. It
preserves the raw ledger rows and fails closed when ownership or net exposure
cannot be proven. This prevents quantity rewriting, duplicate protection, and
readiness-latch bypasses.

## Verification

| Check | Result |
|---|---|
| Focused PEIR regression suite | `55 passed in 36.50s` |
| Host source SHA-256 | `52F103CAD6189E12166C371271B8416732A79A093F1445ED9A292FC11063C47D` |
| Image tag | `peir:netting-fix-20270102` |
| Image manifest | `sha256:ca5e11638a754023d5b024ce67f425f2e71e994c289cc418a06492fcc40bf764` |
| Embedded source SHA-256 | Matches host source SHA-256 exactly |
| Network-disabled image inspection | Residual helper, residual reason, and fail-closed net-exposure control present |
| Network-disabled bytecode compilation | Exit `0` |
| Running `peir:dev` comparison | Helper absent; image was not replaced or restarted |

## Release rule

PEIR may not be promoted from a source checkout by tag name alone. Before any
runtime replacement, the operator must compare the approved source SHA-256 to
the embedded image source SHA-256, verify the image manifest, run the focused
regression suite, and confirm that the running container image ID equals the
approved image ID. A mismatch blocks readiness and formal acceptance.

The corrected artifact is therefore verified but not deployed. The live
container remains intentionally fail-closed and currently reports
`execution.provider_position_safety_failure` on `/ready` and `/health`.
