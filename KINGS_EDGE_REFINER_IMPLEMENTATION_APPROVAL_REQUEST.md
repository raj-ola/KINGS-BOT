# KINGS EDGE REFINER — IMPLEMENTATION APPROVAL REQUEST

**Status:** `OWNER APPROVAL RECORDED FOR STAGE 04 BASELINE SCOPE`  
**Prepared:** 2027-01-01T22:57:07+01:00  
**Approval recorded:** 2027-01-01T23:07:38+01:00, current owner instruction  
**Gate:** Stage 04 implementation approval and baseline  
**Scope:** KINGS Edge Refiner only

## Evidence of current approval state

Before the current instruction, the available owner record was
`EDGE_REFINER_PHASE1B_OWNER_DECISION.md`. It approves the refreshed Phase 1B
package and the conditional KINGS pilot selection, but explicitly keeps Phase
2A activation, genuine-export verification, and runtime work gated. No dated
owner decision was found that authorizes the exact implementation files,
verification actions, environment, or runtime boundaries required by Stage 04.

The owner has now explicitly instructed: “let get through stage 4 now / you
have fully approval to proceed.” In context, this records approval for the
bounded Stage 04 baseline and implementation-boundary work described below.
It does not authorize Stage 05 implementation, deployment, activation, or
controlled operation.

The prior local Edge implementation artifacts remain in the worktree as
pre-existing user work. Their presence is not treated as approval to modify,
deploy, activate, or operate them.

## Approval requested

Approve only the following bounded local implementation-verification scope:

1. **Repository:** `C:\Users\user\Documents\KINGS BOT\KINGS-edge-engine-implementation`
2. **Branch/base:** `codex/independent-edge-refinement`, base `edcf1c72242c3dbcd25f841efb8a6d8ac5e07139`.
3. **Permitted source/config files:**
   - `kings/edge_contract.py`
   - `kings/edge_refiner.py`
   - `kings/edge_service.py`
   - `kings/edge_worker.py`
   - `scripts/edge_preflight.py`
   - `scripts/run_edge_refiner.py`
   - `EDGE_REFINER_INTERFACE.md`
   - `EDGE_REFINER_RUNBOOK.md`
   - `config.example.json`
   - `.env.example`
   - `.dockerignore`
   - `Dockerfile.edge`
   - `docker-entrypoint-edge.sh`
   - `requirements-edge.txt`
4. **Permitted test files:**
   - `tests/test_edge_contract.py`
   - `tests/test_edge_preflight.py`
   - `tests/test_edge_service.py`
   - `tests/test_edge_worker.py`
   - `tests/test_edge_replay.py`
   - `tests/fixtures/peir_edge_export.synthetic.jsonl`
5. **Permitted actions:** inspect, make minimal code/test corrections within
   those paths, run static/unit/replay/preflight tests against synthetic or
   local fixtures, inspect diffs, and produce evidence reports.
6. **Required controls:** PEIR export read-only, separate Edge evidence
   volume, five-minute bounded single-flight collection, 30-day retention,
   fail-closed validation, no credential access, and no automatic promotion.

## Explicit exclusions from this approval request

This request does not authorize:

- PEIR source/schema/configuration/deployment/runtime changes;
- KINGS strategy, configuration, risk, signal, execution, or runtime changes;
- live credentials, live endpoints, exchange access, or orders;
- service start, Docker/container start, deployment, or infrastructure change;
- pilot activation, continuous ingestion, baseline measurement, or controlled
  operational trial;
- automatic strategy/configuration/risk changes or recommendation promotion;
- modifications outside the listed files;
- any multi-bot or cross-bot data path.

## Evidence required before Stage 05 implementation work

The owner decision must be dated and explicitly identify:

- the approved repository/branch and exact file scope above;
- the permitted environment and whether Docker build is allowed separately;
- the required tests and evidence outputs;
- the rollback/disablement procedure;
- the continuing PEIR acceptance and read-only export prerequisites;
- the person/authority granting approval.

Even if this implementation scope is approved, operational activation remains a
separate decision requiring PEIR formal acceptance, an independent review,
genuine export evidence, reconciled closed outcomes, and explicit trial
authorization.

