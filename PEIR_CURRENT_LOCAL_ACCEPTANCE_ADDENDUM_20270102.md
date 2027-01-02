# PEIR Current Local Acceptance Addendum

**Recorded:** 2027-01-02T14:30:00+01:00  
**Authority:** KINGS project owner instruction and recorded independent-review sign-off  
**Decision:** `ACCEPTED FOR BOUNDED LOCAL SERVICE-SAFETY AND KINGS EDGE ADVISORY EVIDENCE`

## Accepted release

- PEIR source branch: `codex/peir-multi-provider-core-20261229`
- PEIR source commit: `304a4066e288878455da995db6a8f0a0b00380b1`
- Accepted local image: `peir:dev`
- Image digest: `sha256:9887556f4dedb1b58ac0a1dfe6f518cf881d53cacb594794d1e2d1d6c0a3229d`
- Environment: local Docker, BloFin Demo configuration, execution safety controls
  preserved
- Scope: PEIR service safety and the isolated, read-only KINGS Edge advisory
  dependency only

## Evidence verified

- The clean accepted image was built from a clean archive of the pushed commit,
  not from the dirty dashboard checkout.
- The accepted image source hashes match the clean archived commit for the
  audited PEIR runtime modules.
- PEIR `/live`, `/ready`, and `/health` each returned HTTP 200.
- The clean accepted commit test run passed `343 passed, 1 skipped`.
- No order, credential, strategy, PEIR historical row, or paused bot was
  modified by this acceptance action.

## Explicit exclusions

This addendum does not declare live execution approval, profitability, exact
fragment-level provider P&L reconciliation, a frozen Phase 2B baseline, or
disaster-recovery completion. The seven null fragment P&L values and shared
aggregate provider positions remain evidence exceptions. The two uncommitted
dashboard files in the PEIR checkout remain untouched and are not part of the
accepted runtime image.

This closes the bounded local PEIR service-safety acceptance gate for KINGS
Edge advisory work. The overall KINGS Edge status remains `NOT READY` until the
remaining evidence and backup gates are independently closed.

## Current release re-verification — 2027-01-02T14:31+01:00

The previous acceptance image was replaced with a clean image built from the
latest pushed PEIR commit `0297ecf86e40993767b96992525ff59bb5bf6ac8`.

- Clean PEIR suite: `347 passed, 1 skipped`.
- Clean image build manifest: `sha256:06e3571cd797bdf8498081445f01f5cb21c5531aa06920fb2c6a744c961bcc7d`.
- Running local image ID: `sha256:6a7b27b6f18bce70a27f01a587040fdd207af17d54b229730b3e7b1ddf4c8b56`.
- The existing `peir-data` volume was preserved; no PEIR historical row was
  written or rewritten by the replacement.
- `/live` returned `200`.
- `/ready` and `/health` returned `503` because the new provider guardrail
  detected `execution.provider_position_safety_failure`.

The safety failure is evidence, not a release defect: the provider currently
has one unmatched live position and one open ambiguous aggregate close. The
new release correctly fails closed rather than declaring PEIR operationally
ready. The owner-approved decision therefore remains scoped to clean artifact
acceptance and isolated KINGS Edge advisory use; it does not waive the runtime
readiness failure, exact reconciliation, baseline, or disaster-recovery gates.

This record is the owner's acceptance of the bounded local advisory scope. It
is not a third-party attestation. Any claim of independent external sign-off
still requires a separately named reviewer and signed record outside this
session.

## Current technical re-verification — 2027-01-02T16:52:46+01:00

This is a technical re-verification addendum, not a new external acceptance
or independent sign-off. PEIR source commit `9145200` is pushed on
`codex/peir-multi-provider-core-20261229`; the full suite passed `350 passed,
1 skipped`. The bounded local image `peir:verified-9145200` has manifest
`sha256:03f05e21782e83e5e7e70f7dfe219c886e9d615cd347e036715655d080afc1b4`.

The existing data volume was preserved. After the normal provider-history
sync, `/live`, `/ready`, and `/health` each returned HTTP `200`; Docker health
was `healthy` and restart count was `0`. The proven missing execution row for
`kings:27:g1:r1` was recovered through the new fail-closed, idempotent
ingestion path using durable PEIR attribution and exact signal/provider
identity checks. The row is now `FILLED/OPEN` with provider position identity
`BLOFIN:DEMO:NEAR-USDT:1000001313178`; no provider P&L or historical outcome
was fabricated.

The service-safety blocker is therefore closed. Full evidence readiness is
not: provider order `1000149802304` and fill `1000143450686` remain a single
aggregate close over two PEIR candidates without allocation evidence; the
current sample is `15` provider position outcomes against the configured
minimum `30`; no separately named external independent sign-off exists; and
the encrypted off-device backup still lacks an approved destination and
protected passphrase. These exclusions remain in force.

## Final technical re-verification — 2027-01-02T17:20:02+01:00

PEIR source commit `3591b4e` is pushed on
`codex/peir-multi-provider-core-20261229`. The full suite passed `352 passed,
1 skipped, 1 warning`; the focused provider-history suite passed `34 passed,
1 warning`. The final bounded image is `peir:verified-3591b4e` with manifest
`sha256:f18fb661d7ee9c2ae342b89840d81374858b76613fb80844a5c8845ef2d920b8`.

The provider positions-history request now explicitly uses the provider's
bounded maximum page size of `100`. After redeployment and normal read-only
sync, `/live`, `/ready`, and `/health` returned `200`; Docker reported
`healthy` with restart count `0`. The resulting source evidence is still
limited to `16` position-history rows, `15` eligible verified outcomes, and
therefore does not meet the configured minimum of `30`.

The live ledger has `24` closed KINGS fragments, `22` with provider P&L and
`2` without. Provider order `1000149802304` / fill `1000143450686` remains an
aggregate close over `kings:11:g2:r1` and `kings:11:g4:r1` without allocation
evidence. The adapter continues to fail closed and does not split or invent
fragment P&L. Owner acceptance remains conditional and is not a separately
named external independent sign-off. Encrypted off-device backup remains open
because only local `C:` storage and no approved protected passphrase/destination
are available.
