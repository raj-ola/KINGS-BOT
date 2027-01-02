# EDGE REFINER — PILOT SELECTION REPORT

**Selection decision:** `KINGS ONLY — CONDITIONAL RECOMMENDATION`  
**Pilot activation:** Not approved  
**Reason:** PEIR is operational locally, but formal acceptance and independently verified performance data remain open

## Selection method

KINGS is the only candidate assessed in this handoff. The owner explicitly
excluded the second requested candidate from this pass, so no runtime, data,
or readiness conclusion is made for that candidate. Other bots remain outside
this pilot decision unless separately approved.

Candidates were assessed against:

1. Data completeness and provenance.
2. Historical outcome availability.
3. Signal volume without conflating signals with fills.
4. Strategy and instrument stability.
5. Long/short and instrument coverage.
6. Risk and execution complexity.
7. Operational readiness and isolation.
8. Resource requirements.
9. Ability to measure improvement against a frozen baseline.

Unsupported claims were marked `NOT VERIFIED`; no candidate was treated as
ready merely because a repository or contract exists.

## Candidate comparison

| Candidate | Evidence available | Strengths | Blocking gaps | Result |
|---|---|---|---|---|
| **KINGS** | Read-only source DB, isolated Edge service, current operational health, two-symbol universe, lifecycle records, 64 PEIR snapshots with unique snapshot identities | Best inspectability; stable approved universe; independent Edge boundary already exercised; live PEIR handoff | 0 confirmed/paper outcomes; snapshots are bot-attested/not independently verified; incomplete rejected/missed/near-miss/cost coverage; formal acceptance open | **Strongest conditional pilot** |
| Owner-excluded candidate | Not assessed by current owner instruction | No unsupported conclusion | No readiness or pilot decision made | **OUT OF SCOPE** |
| SHARK | Portfolio boundary says independent; no Edge evidence | Independence is preserved | Must not share KINGS state or pilot communication; no readiness data | **Excluded from this pilot** |

## Recommended pilot: KINGS, after gate closure

KINGS is recommended as the first pilot candidate, not as a live or active
pilot. The recommendation is based on evidence density and bounded scope:

- NEARUSDT and AAVEUSDT are the approved universe already present in the
  current KINGS project evidence.
- The current Edge service is isolated, observation-only, read-only against the
  KINGS source database, and writes to separate evidence/report storage.
- The KINGS report already distinguishes lifecycle observations, stale inputs,
  unavailable event classes, and insufficient evidence.
- The service has a bounded five-minute schedule, a single-flight worker,
  health/readiness endpoints, and no order or strategy mutation path.
- The scope is small enough to establish a reproducible reference design before
  any later bot duplication.

These are suitability characteristics, not proof that KINGS has a profitable
edge.

## Narrow pilot scope after approval

The pilot should initially cover only:

- KINGS as the single source bot;
- NEARUSDT and AAVEUSDT only;
- explicitly versioned strategy methods and timeframes present in the frozen
  dataset;
- read-only historical analysis and paper/replay validation;
- no automatic recommendation promotion, live configuration write, order,
  credential change, or deployment action.

SHARK is explicitly outside this scope and must remain fully independent.

## Objective improvement measurement

Before data is inspected for a result, the owner must approve the baseline
population and metrics. The comparison should predeclare:

- net outcome after actual recorded fees, funding, and slippage;
- expectancy and drawdown with sample counts and confidence limits;
- long/short and symbol-level coverage;
- signal-to-fill and lifecycle completeness;
- stale/missing-input and reconciliation rates;
- detection latency and duplicate/missed-alert rates where measurable;
- out-of-sample performance versus the frozen approved baseline.

No target uplift is invented in this report. A result is inconclusive when the
data cannot support the metric, the sample is too small, or the comparison is
exposed to leakage or hindsight.

## Pilot stop conditions

Stop and return to owner review if any of the following occurs:

- PEIR evidence is stale, conflicting, unauthenticated, or not independently
  reconciled.
- A bot identity, strategy version, symbol, timeframe, or dataset cannot be
  attributed unambiguously.
- A proposal would require changing live strategy/configuration/risk/execution.
- A test uses future data, undocumented costs, or a changed baseline.
- An Edge service can read another bot's state or communicate with another Edge.
- Resource use exceeds the approved deployment resource envelope.
- Monitoring, backup, rollback, or approval records are missing.

## Selection decision

**Recommend KINGS as the only conditional reference pilot. Do not activate it.**
The pilot becomes eligible only after PEIR formal acceptance, a clean reviewed
release, at least one authenticated PEIR snapshot, independent verification of
its measurement period, and explicit owner approval of the pilot scope. PEIR
remains in scope as the intended future Edge Refiner handoff; it is not retired
or excluded.

No Edge Refiner work begins on any other bot until it is operational,
independently verified, and separately approved.

