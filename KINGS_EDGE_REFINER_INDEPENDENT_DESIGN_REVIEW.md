# KINGS EDGE REFINER — INDEPENDENT DESIGN REVIEW

**Review type:** Internal design challenge and evidence review  
**Reviewed:** 2027-01-01T22:47:21+01:00  
**Scope:** KINGS Edge Refiner final design and readiness package  
**Result:** `NOT READY FOR ACTIVATION`  

This document is an internal challenge of the design and evidence. It is not
an external independent reviewer sign-off and must not be represented as one.

## Challenge findings

| ID | Severity | Challenge | Evidence | Disposition |
|---|---|---|---|---|
| IDR-01 | Critical | PEIR formal acceptance is not demonstrated by the current package. | PEIR reports state operational acceptance open and not ready for final acceptance. | Open hard gate; owner/PEIR evidence required. |
| IDR-02 | High | The reported runtime counts cannot be reproduced from the checked-in PEIR database. | Read-only `mode=ro` queries at closure time returned zero rows in the relevant tables. | Open evidence gap; require a genuine approved export or immutable runtime extract. |
| IDR-03 | High | Snapshots do not establish performance outcomes. | Prior reports record zero confirmed/paper outcomes and no independently reconciled closed sample. | Open data gate; prohibit calibration/profitability claims. |
| IDR-04 | High | No external independent review sign-off is present. | PEIR final security report and Stage 02S register keep independent review open. | Open approval gate. |
| IDR-05 | High | A recommendation could be overread as a strategy change unless the approval boundary remains explicit. | Final design §§1 and 6; owner decision record. | Mitigated by design: advisory-only, versioned, owner-controlled. Recheck at implementation review. |
| IDR-06 | Medium | Export provenance, cursor, and conflict handling must be evidenced with a real approved export, not only synthetic fixtures. | Final design §§2–4; synthetic tests are prior local evidence. | Partially mitigated; operational evidence required. |
| IDR-07 | Medium | Five-minute collection and 30-day retention are design constraints, not target-environment proof. | Worker/resource/retention tests are local; no deployment is authorized here. | Open operational verification gate. |
| IDR-08 | Medium | The current source checkout is not the runtime evidence volume used by earlier reports. | Read-only database query result and prior report comparison. | Mitigated by explicit status downgrade to not reproduced; source handoff required. |

## Design challenge conclusion

The architecture is coherent for an isolated advisory system and contains the
necessary safety controls. The evidence package is not sufficient to authorize
operation because the critical dependency, source-record reproducibility,
outcome sample, and independent-signoff gates remain open.

## Re-review after documentation corrections

The final design was re-read after adding the component boundary, failure
boundary, explicit metric formulas and exclusions, field-status classification,
and independent versioning rules. The corrections close documentation
completeness findings for those sections. They do not close the evidence,
PEIR-acceptance, independent-signoff, or owner-approval gates. The review
result remains `NOT READY FOR ACTIVATION`.

## Required independent sign-off package

An external reviewer or separately authorized independent party must review the
accepted PEIR release, the KINGS export contract, the identity/outcome joins,
the no-write boundary, the resource/retention controls, and the owner approval
workflow. The resulting dated sign-off must name the reviewed release, scope,
environment, findings, and residual risks.

