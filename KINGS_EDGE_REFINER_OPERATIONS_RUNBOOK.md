# KINGS Edge Refiner — Operations Runbook

This runbook is for the dedicated local Edge image only. It is not an
activation authorization.

## Preconditions

1. PEIR formal acceptance and independent review are closed.
2. A genuine owner-approved PEIR JSON/JSONL export is available.
3. A protected `KINGS_EDGE_API_TOKEN` is provisioned outside source control.
4. The owner separately approves the exact host, volumes, port binding and
   activation action.

## Start/verify procedure

Use `Dockerfile.edge`, a read-only `/peir-export` mount and writable isolated
`/edge-data`. Run `scripts/edge_preflight.py` first and stop on `FAIL`. Start
only under a separately approved activation plan. Verify `/live`, authenticated
`/ready`, authenticated `/health` and authenticated `/report` in that order.

## Monitoring

Record readiness, latest run status/age, consecutive failures, source path,
evidence fingerprint, report timestamp, retention state and audit-log errors.
Never log the API token. A missing/invalid export must leave the service
degraded and must not create synthetic evidence.

## Disablement/recovery

Stop the Edge container, preserve the separate evidence volume, retain the last
report/audit/run records, and use the approved image/configuration rollback.
Do not modify PEIR or KINGS state during Edge disablement. Re-enable only after
preflight and owner checkpoints pass.

The detailed command reference remains `EDGE_REFINER_RUNBOOK.md`.
