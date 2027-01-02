# EDGE REFINER — PHASE 1B OWNER DECISION

**Decision:** `PHASE 1B APPROVED — PEIR ACCEPTANCE NOT VERIFIED`  
**Phase:** 1B Independent Audit Verification and Pilot Selection  
**Owner approval:** Explicitly received for the refreshed Phase 1B package at 2027-01-01T20:00:15+01:00  
**Implementation authorization:** Phase 1B approval recorded; Phase 2A activation remains gated on a genuine PEIR export and runtime verification  
**Next phase:** Phase 2A local operating mode; Phase 2B remains blocked

## Decision summary

Phase 1B discovery verification and design review are complete, and the owner
has approved this package. That approval closes the Phase 1B owner gate; it
does not substitute for PEIR formal acceptance or independently verified
performance evidence. PEIR is locally operational in a BloFin Demo context,
not formally accepted as a fully deployed and operational production/customer
system. The latest PEIR acceptance evidence explicitly keeps later gates
blocked and records `NOT READY for final acceptance`.

The current PEIR runtime is operational locally and its live volume contains 64 KINGS
edge-performance snapshots. Those snapshots are `BOT_ATTESTED` and currently
`NOT_VERIFIED`, with zero confirmed/paper outcomes in the current KINGS report.
There is still no independently reconciled performance evidence on which to
calibrate, compare, or select a validated recommendation.

## Owner approval record

The owner explicitly approved the refreshed Phase 1B package. This approval
closes the Phase 1B owner gate and accepts the KINGS-only conditional pilot
recommendation. It does not treat conversational approval as evidence of
PEIR's formal acceptance. Current read-only checks verify KINGS→PEIR
connectivity and 64 persisted snapshots; runtime Edge activation still
requires a genuine PEIR JSON/JSONL export and successful preflight.

## Pilot decision

**Conditional recommendation: KINGS only.**

KINGS is the only in-scope bot for this project phase. All other bots remain
paused and disconnected. No multi-bot pilot, shared multi-bot Edge engine, or
cross-bot evidence path is in scope. The objective is one dedicated KINGS Edge
Refiner Engine first.

KINGS is the strongest candidate because its scope, source database, lifecycle
records, isolated Edge service, health contract, and report limitations are the
most inspectable in the available evidence. This is not pilot approval and not
a profitability claim.

SHARK is excluded from this pilot and must remain independent of KINGS and all
other bot projects in storage, runtime, credentials, communications, and
approval history.

Paused and disconnected bots were not assessed in this handoff. No readiness or
pilot conclusion is made for them.

## Remaining requirements before runtime activation and Phase 2B

The owner must explicitly approve all of the following in a later decision:

1. PEIR formal operational acceptance after independent review.
2. The accepted PEIR release, deployment target, and rollback package.
3. The versioned evidence contract and the distinction between bot-attested and
   independently verified records.
4. KINGS as the single pilot, limited to its approved symbols and frozen scope.
5. Successful local Phase 2A preflight, container health, and latest-export
   collection evidence under the approved operating mode.
6. The baseline metrics, cost treatment, sample sufficiency, out-of-sample
   policy, and experiment stop conditions.

## Stop conditions remain active

Do not begin Phase 2 if PEIR evidence is stale or conflicting, the release is
dirty/unreviewed, a snapshot cannot be reconciled to provider/PEIR records, a
credential boundary is unclear, or any design would allow automatic
strategy/configuration/risk/execution changes.

## Explicit non-actions

During this consolidated Phase 1B handoff:

- no Edge Refiner code was implemented or modified;
- no PEIR source, schema, credentials, or deployment was modified;
- no bot strategy, configuration, risk limit, or execution path was modified;
- no service was deployed or restarted;
- no exchange was activated and no order was placed, modified, or closed;
- no automatic strategy modification was enabled;
- no Phase 2 work was started, advanced, deployed, or activated;
- no continuous PEIR ingestion or baseline measurement was enabled.

## Runtime activation criteria

Proceed beyond the current local activation boundary only after the evidence
package contains:

- formal PEIR acceptance and independent reviewer sign-off;
- clean accepted release and verified target deployment;
- passing readiness/restart/backup/rollback evidence;
- at least one authenticated KINGS snapshot in PEIR;
- independent reconciliation of that snapshot to immutable PEIR/provider
  records;
- approved pilot scope and the Phase 2A test/resource evidence.

PEIR remains active and in scope for future Edge Refiner work. It is not
retired, excluded, or replaced by another dependency.

## Gate 1 result

**APPROVED.** The refreshed Phase 1B findings and KINGS-only conditional pilot
recommendation are accepted. Formal PEIR acceptance, independent outcome
reconciliation, and runtime activation remain separately gated. Phase 2B
baseline measurement remains blocked until independently reconciled closed
outcomes exist.

## Closure addendum — 2027-01-01T22:47:21+01:00

The final KINGS-only closure pass performed a read-only SQLite check against the
checked-in PEIR database. The relevant tables returned zero rows, so the prior
runtime figures of 64 snapshots, 42 orders, 1 open trade, 71 lifecycle rows,
and 68 notifications remain report-attested rather than independently
reproduced source-record counts. This does not reverse the Phase 1B approval;
it records the evidence limitation precisely.

The final design, traceability matrix, internal design challenge, PEIR formal
acceptance matrix, and master evidence register are complete. No new
implementation, deployment, container, collection, activation, or baseline
measurement was authorized or performed by this closure pass. The next gate
still requires PEIR formal acceptance, independent review, a genuine approved
export, independently reconciled closed outcomes, and a separate owner decision.

