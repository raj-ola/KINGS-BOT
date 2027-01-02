# EDGE REFINER — IMPLEMENTATION BLUEPRINT

**Status:** Phase 1B design artifact — implementation not authorized in this handoff  
**Phase 2 authorization:** Not exercised in this handoff; all Phase 2 gates remain preserved  
**Target host:** To be selected by the owner during an approved deployment decision  
**Pilot candidate:** KINGS, conditional  
**Safety mode:** Advisory, validation-only, no automatic promotion

## 1. Preconditions

Do not begin implementation until all of these are directly evidenced:

1. PEIR has a formal operational acceptance decision and independent review.
2. The accepted PEIR release is clean, versioned, deployable, and has a tested
   rollback package.
3. PEIR is deployed on the approved target and `/live`, `/ready`, `/health`,
   storage, backup, and restart checks pass.
4. The PEIR edge-performance contract is extended or approved to carry complete
   measurement provenance and independently verifiable outcome references.
5. At least one KINGS snapshot is published through the authenticated route and
   independently reconciled to PEIR/provider evidence.
6. The owner explicitly approves KINGS as the pilot and approves Phase 2A.

## 2. Target architecture

```text
KINGS runtime
  -> authenticated, bounded snapshot publisher
  -> PEIR accepted intake / durable ledger
  -> read-only verified evidence projection
  -> KINGS Edge Refiner only
       -> isolated evidence store
       -> frozen baseline
       -> diagnostics
       -> advisory proposals
       -> isolated replay/paper validation
       -> owner-facing reports
```

PEIR is the handoff boundary, not an Edge-to-Edge communication bus. The KINGS
Edge Refiner has no route to any other bot's state. Each later bot receives its
own service, storage, credentials, report path, and approval history. SHARK
remains independent.

## 3. Lean component plan

Use one bounded service per bot and one bounded periodic collection/evaluation
loop. Do not add a second central performance database, duplicate market-data
pipeline, autonomous agent fleet, dashboard worker, or uncontrolled archive.

### Phase 2A — read-only data foundation

- Consume only the approved PEIR projection/export and bot-local immutable
  source references.
- Validate identity, timestamps, schema, freshness, duplicates, conflicts,
  missing fields, and source provenance.
- Store raw input hash, normalized record, validation result, and source cursor
  in the bot's separate evidence DB.
- Never write to PEIR, KINGS, orders, positions, strategy files, or config.
- Test repeated collection, interruption, restart, stale data, malformed data,
  duplicate data, source immutability, and rollback.

### Phase 2B — baseline measurement

- Freeze a dated dataset and hash it.
- Define population rules before calculating metrics.
- Keep long/short, symbol, timeframe, method, open/incomplete, rejected,
  invalidated, and closed populations separate.
- Reconcile outcomes to provider-confirmed fills where available.
- Record gross and net metrics only when costs are actual or explicitly
  unavailable.
- Produce a baseline version and reproducible report.

### Phase 2C — diagnostics

Create immutable findings only when supported by the frozen baseline:

- false positives, late entries, missed/near-miss coverage;
- lifecycle and alert delivery defects;
- direction, symbol, method, timeframe, and regime concentration;
- deterioration versus prior approved periods;
- stale inputs, missing data, attribution conflicts, and cost gaps;
- leakage, hindsight, small-sample, and multiple-comparison risks.

Diagnostics do not generate executable changes.

### Phase 2D — recommendations

Convert eligible findings into versioned, non-executable proposals. Include
evidence hashes, expected benefit, trade-offs, risks, approval state, rollback,
and a Phase 2E test plan. Proposals remain `PENDING_HUMAN` until approved.

### Phase 2E — controlled validation

- Use only explicitly approved recommendation IDs and versions.
- Preserve the approved baseline.
- Use chronological development/validation/out-of-sample separation.
- Include documented fees, funding, slippage, latency, and fill assumptions.
- Run sensitivity and leakage checks.
- Classify results as `VALIDATED_FURTHER_REVIEW`, `REJECTED`, `INCONCLUSIVE`,
  `BLOCKED`, or `NEEDS_NEW_VERSION`.
- Never promote automatically.

### Phase 2F — reporting and monitoring

Monitor collection, freshness, data quality, baseline fingerprints, diagnostics,
proposal state, experiment state, resource use, failures, restart count,
backup/restore, and approvals. An alert may notify the owner; it may not change
trading behavior.

## 4. Proposed evidence contract additions

The existing PEIR contract has useful identity and idempotency controls but is
not sufficient for independent verification. Before implementation, approve a
versioned contract containing:

- `source_bot`, `snapshot_id`, `edge_id`, `edge_version`, `strategy_ref`,
  `artifact_digest`, and `baseline_id`;
- `period_start`, `period_end`, timezone, source clock status, and dataset hash;
- symbols/instruments, directions, timeframes, and strategy-method scope;
- signal population counts and explicit lifecycle coverage;
- immutable references to PEIR execution/trade/fill records;
- provider-confirmed realized P&L, fees, funding, slippage, and cost status;
- paper/replay/live environment label;
- data-quality and reconciliation results;
- resource observations and report hash;
- provenance status: bot-attested, PEIR-recorded, independently verified, or
  insufficient evidence.

The contract must remain append-only and idempotent. Out-of-order, stale,
malformed, conflicting, and replayed snapshots must be rejected or explicitly
classified without overwriting prior evidence.

## 5. Deployment resource boundary

The deployment host will be selected and approved separately. Any future
deployment must use explicit per-bot resource limits, bounded retention,
health checks, backups, and rollback evidence. The host decision is not a Phase
1B dependency gate and does not change PEIR's status as the intended future
authenticated handoff for Edge Refiner.

## 6. Release and rollback

Every release must have a clean commit, artifact digest, configuration hash,
pre-deploy backup, health evidence, baseline compatibility result, and rollback
reference. Rollback stops the Edge service or restores its prior artifact and
report version; it never edits a bot strategy or PEIR execution state.

## 7. Current blueprint decision

This blueprint remains a design-only deliverable from Phase 1B. No Phase 2
implementation, continuous PEIR ingestion, deployment, or baseline measurement
was started in this handoff. Pre-existing local Phase 2A artifacts from an
earlier conversation are preserved but were not advanced, deployed, or treated
as formal acceptance evidence here. Any future implementation requires a new
owner-approved work package after the current Phase 1B gate is closed.

