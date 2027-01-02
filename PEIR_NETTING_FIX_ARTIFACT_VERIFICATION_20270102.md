# PEIR Netting Fix — Artifact Verification Record

**Observed:** 2027-01-02T10:43:02+01:00  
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
| Host source SHA-256 | `9DD19B5E88B23701D207DA0C987B4203B7EB63F0C4EB9B9AF3160E1B27FA9DB6` |
| Image tag | `peir:release-20270102` / running `peir:dev` |
| Image manifest | `sha256:7aff1927c2bc0997db197ab69753f41bb4aef586244705ec228f3ebb0c8f3045` |
| Embedded source SHA-256 | Matches host source SHA-256 exactly |
| Network-disabled image inspection | Residual helper, residual reason, and fail-closed net-exposure control present |
| Network-disabled bytecode compilation | Exit `0` |
| Running `peir:dev` comparison | Image ID and embedded source hash match the committed release; helper present |

## Release rule

PEIR may not be promoted from a source checkout by tag name alone. Before any
runtime replacement, the operator must compare the approved source SHA-256 to
the embedded image source SHA-256, verify the image manifest, run the focused
regression suite, and confirm that the running container image ID equals the
approved image ID. A mismatch blocks readiness and formal acceptance.

The corrected artifact is deployed locally through the approved bounded
replacement. The live container remains fail-closed for any unresolved future
ownership mismatch and currently returns 200 on `/live`, `/ready`, and
`/health`; no order or historical ledger write was performed by this change.
