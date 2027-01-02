# EDGE REFINER — SECURITY AND GOVERNANCE

**Status:** Design controls defined; implementation remains blocked  
**Authority model:** Explicit owner approval for every strategy-change proposal

## Governance boundary

Edge Refiner is an advisory and validation system only. It may analyze
historical records, identify weaknesses, generate versioned recommendations,
run approved isolated validation, compare results with an approved baseline,
and produce evidence for owner review.

It must never automatically rewrite a live strategy, bot configuration, risk
limit, credential, deployment, or execution process. It must never place,
modify, or close an order. A recommendation is not an approval, and a
validation result is not a promotion.

## Evidence states

Every record and report must carry one of these provenance labels:

- `BOT_ATTESTED`: submitted by the named bot through authenticated PEIR intake.
- `PEIR_RECORDED`: persisted by PEIR with idempotency and conflict checks.
- `INDEPENDENTLY_VERIFIED`: reconciled by a separate verifier against PEIR,
  provider, and immutable source records.
- `PAPER_OR_REPLAY`: isolated non-live validation evidence.
- `INSUFFICIENT_EVIDENCE`: missing, stale, conflicting, or too-small evidence.
- `NOT_VERIFIED`: the check was not performed or cannot be established.

Reports must never collapse these states into a single “performance” number.

## Isolation model

Each bot must have a separate Edge Refiner boundary:

| Boundary | Required control |
|---|---|
| Process | Separate service/container and service account per bot |
| Storage | Separate evidence DB, report path, baseline namespace, proposal namespace, and approval log |
| Source | Read-only access to that bot's PEIR projection/source records only |
| Credentials | No exchange, broker, Telegram, dashboard, or other execution secrets |
| Network | Authenticated internal interface; no public listener; no Edge-to-Edge network path |
| Reports | Bot-specific identifiers and audit history; no cross-bot aggregation inside an Edge |
| Approval | Owner approval bound to bot, proposal version, validation version, and rollback reference |

The eventual approved host may host isolated services, but hosting does not
create shared Edge state. PEIR remains an active intended authenticated handoff
boundary; one Edge must not query another Edge or infer another bot's state.
SHARK remains independent of KINGS and all other bot projects in data,
credentials, runtime, and recommendation history.

## Credential controls

- Use protected secret files or a secret manager for PEIR publisher
  authentication and any required internal transport credential.
- Never pass a bot's exchange/API credentials into Edge Refiner.
- Never mount the bot's full `.env` into an Edge container.
- Allowlist only non-secret configuration variables needed by the Edge process.
- Do not put HMAC keys, tokens, passwords, private keys, account identifiers,
  or provider responses containing secrets in logs, reports, screenshots, or
  commits.
- Rotate the dedicated internal credential through the approved PEIR runbook;
  do not reuse an exchange key as an Edge/PEIR publisher key.

The existing KINGS runbook example uses a full `--env-file` deployment command.
That is a documentation security gap for future use: the safe deployment form
must pass only allowlisted non-secret Edge variables. The currently deployed
KINGS Edge instance was started with explicit non-secret Edge variables and a
read-only source mount; this report does not change that deployment.

## Interface controls

- Authenticate bot publishers with source-scoped HMAC and replay protection.
- Bind the authenticated source identity to the payload; reject spoofing.
- Require stable snapshot identity and reject conflicting reuse.
- Enforce bounded payload size, timestamp/freshness, numeric ranges, and
  enumerated status/deployment values.
- Add a mandatory measurement-period, dataset-fingerprint, baseline, and
  outcome-provenance contract before using snapshots for Edge analysis.
- Keep dashboard/report routes authenticated and read-only.
- Make missing, stale, or unverifiable evidence fail closed to
  `INSUFFICIENT_EVIDENCE`.

## Recommendation governance

Each recommendation must have:

- immutable recommendation ID and version;
- source bot, Edge version, strategy reference, and baseline ID;
- evidence dataset/report hashes;
- problem statement, hypothesis, expected benefit, and trade-offs;
- risk assessment and affected scope;
- isolated validation plan and out-of-sample criteria;
- owner decision state: `PENDING_HUMAN`, `APPROVED_FOR_VALIDATION`,
  `REJECTED`, `VALIDATED_FURTHER_REVIEW`, or `APPROVED_FOR_IMPLEMENTATION`;
- explicit rollback reference;
- decision actor, timestamp, and reason.

`APPROVED_FOR_IMPLEMENTATION` still requires a separate change-control action.
Edge Refiner itself must not execute that action.

## Audit and recovery

Retain append-only records for ingestion, validation, baseline freeze,
recommendation creation, approval, experiment execution, result classification,
incidents, restarts, and rollback. Use bounded retention approved by the owner;
do not accumulate unlimited raw history or duplicate PEIR pipelines.

Backups must be encrypted, access-controlled, tested for restore, and separated
by bot. Restore evidence must include hashes and a clear recovery point. A
failed or stale Edge service must not be reported as healthy and must not block
the bot's independent operation.

## Governance decision

The controls above are the minimum design boundary. They do not authorize
implementation. PEIR acceptance, a clean reviewed release, and explicit owner
approval remain prerequisites. PEIR is not retired or out of scope; it remains
the intended future Edge Refiner handoff dependency.

