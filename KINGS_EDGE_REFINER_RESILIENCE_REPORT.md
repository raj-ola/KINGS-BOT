# KINGS Edge Refiner — Resilience Report

**Verdict:** `ISOLATED FAILURE/RECOVERY CONTROLS PASS`

Evidence covers missing export failure, failed-run recording, next-pass
survival, single-flight overlap rejection, restart reuse without duplicate
snapshot rows, malformed/oversized input rejection, retention pruning and
atomic report replacement.

Bounded behavior is configured with a five-minute interval, a 60-second pass
timeout, a bounded export size and 30-day local retention. Queue overlap is
skipped rather than accumulated.

Not performed: host restart, production load, PEIR outage exercise, or live
provider recovery. Those require a separately approved environment and are not
needed to verify the isolated foundation.
