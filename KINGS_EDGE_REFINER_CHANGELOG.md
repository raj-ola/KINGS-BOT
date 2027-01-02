# KINGS Edge Refiner — Changelog

## Current build — 2027-01-01

### Added or hardened

- Added protected bearer-token authentication for read-only service endpoints.
- Added `Dockerfile.edge`, `requirements-edge.txt` and an Edge-specific entrypoint.
- Corrected the Edge image default command to `kings.edge_service:app` on port
  `8081`.
- Corrected default PEIR export, evidence and report paths to `/peir-export` and
  `/edge-data`.
- Added deterministic synthetic PEIR export fixture for isolated smoke tests.
- Added authenticated service tests and updated Edge operating documentation.
- Aligned README, interface and runbook statements with PEIR-export-only
  recurring operation.

### Preserved

- Existing observation-only analytics, lifecycle, replay, retention and report
  behavior.
- Existing KINGS strategy/execution code and its deployment image contract.
- No runtime deployment, PEIR modification, credential change or order action.

## Release state

This is a local implementation candidate, not a released or deployed artifact.
Commit, independent review, owner acceptance and separate activation approval
are still required.
