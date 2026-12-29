# KINGS -> PEIR local integration decision log

Date: 2026-12-29

## Source boundaries

- KINGS integration worktree: `C:\Users\user\Documents\KINGS BOT\KINGS-local-integration-20261229`
- GitHub repository: `https://github.com/raj-ola/KINGS-BOT.git`
- Pinned KINGS source: `origin/feat/kings-full-development` at commit
  `16aab00` (`Add Python 3.12 regression and Docker CI`).
- The pre-existing dirty worktree at
  `C:\Users\user\Documents\KINGS BOT\OLD KINGS-BOT` was not modified,
  reset, overlaid, or used as the integration source.
- PEIR local source is pinned to GitHub `raj-ola/PEIR` `main` at commit
  `8544625288f8c2b9d0afa383fc718bb56924a9`, with the reviewed local PEIR
  runtime corrections documented in its own decision log.

## Integration boundary

- KINGS remains an independent signal-generation and manual-execution-only
  service for NEARUSDT and AAVEUSDT.
- The PEIR publisher is disabled by default (`PEIR_ENABLED=0`).
- When explicitly enabled, KINGS sends only authenticated `peir.signal.v1`
  envelopes and complete `peir.signal_lifecycle.v1` snapshots.
- The HMAC secret is read from an external protected file. It is not stored in
  source, logs, test output, or this document.
- The publisher uses HMAC v2, bounded retries, fresh request nonces, stable
  signal/snapshot idempotency keys, and no exchange or order APIs.
- PEIR publication failures are recorded in KINGS health state and do not
  convert a market observation into an execution instruction.
- KINGS entry zones are preserved in metadata; PEIR's scalar `entry_price` is
  explicitly the validated zone midpoint.

## Bybit venue migration — 2026-12-29

- KINGS now uses Bybit V5 linear public market data for NEARUSDT and AAVEUSDT.
- REST ticker, completed kline, and order-book snapshot handling validates the
  Bybit response envelope and keeps the existing KINGS symbol allowlist.
- Public WebSocket order-book topics use Bybit snapshot/delta semantics and
  ticker topics provide mark-price observations. Bybit snapshots replace the
  local book; deltas are normalized to the existing sequence-checked local
  book contract.
- No Bybit private stream, account endpoint, order endpoint, or execution
  permission was added. PEIR execution remains disabled.
- Bybit's native daily candles are aggregated into complete UTC 3D candles so
  the approved KINGS context timeframes remain 1H/1D/3D/1W/1M.
- The pre-existing dirty worktree was not reset, overlaid, or source-cleaned.
  Generated artifacts were moved to the external backup area only.

## Bybit Demo account preflight — 2026-12-29

- Added a dedicated read-only HMAC client and `scripts/bybit_demo_preflight.py`.
- The client reads only the protected external credential file; no key or
  secret is stored in source, logs, tests, or Git.
- It calls only Bybit Demo `query-api` and wallet-balance inspection endpoints.
  It never places, amends, cancels, transfers, withdraws, or enables execution.
- The real Demo preflight was attempted with the supplied file, but this host
  could not reach `api-demo.bybit.com` and returned outbound `ConnectError`.
  Authentication, permissions, and wallet state are therefore **NOT VERIFIED**.
- Follow-up Windows diagnostics verified the blocker occurs before HTTP
  authentication: DNS resolution failed, `Test-NetConnection` to TCP 443 was
  false, and an HTTPS request could not be established. This is not evidence
  that the supplied API key or secret is invalid.

## Verification

- KINGS baseline before the connector: 173 tests passed in the isolated
  Python 3.12 integration environment.
- Connector-focused suite: 8 tests passed.
- KINGS full suite after implementation and idempotency correction: 181 tests
  passed; one existing dependency warning remains (`httpx` / Starlette test
  client deprecation).
- `compileall -q kings tests scripts`: exit 0.
- `git diff --check`: exit 0.
- After the Bybit migration, Demo account client, and venue-specific regression
  additions: **187
  tests passed** in the isolated integration environment; one existing
  Starlette/httpx deprecation warning remains.
- `compileall -q kings tests scripts`: exit 0 after the Bybit migration.
- A read-only Bybit public preflight was attempted for both symbols and failed
  with outbound `ConnectError` retries on this host. Public-provider runtime
  connectivity is therefore **NOT VERIFIED** here.
- Cross-service loopback rehearsal: the actual KINGS publisher and mapping sent
  one synthetic signal and one lifecycle snapshot to a disposable PEIR ledger;
  first receipts returned HTTP 202 accepted, identical retries returned HTTP
  202 with `accepted=false`, and both generated payloads were stable across
  retries.
- Cross-service disposable ledger: SQLite integrity `ok`; one synthetic signal;
  zero execution orders for that signal; one lifecycle snapshot.
- Restored PEIR runtime ledger remained unchanged at 84 signals and 19
  execution orders. PEIR listener/process counts were zero after shutdown.

## Full local runtime smoke

- Disposable smoke root:
  `C:\Users\user\Documents\PEIR LOCAL BACKUPS\kings-runtime-smoke-20261229`
- PEIR ran on loopback `127.0.0.1:8185` and the clean KINGS worktree ran on
  loopback `127.0.0.1:8080` with synthetic protected HMAC material.
- Historical pre-migration evidence: KINGS `/live`, `/ready`, and `/health`
  returned HTTP 200. Both Binance public order books synchronized and both
  read-only market streams connected. This rehearsal predates the Bybit
  migration and is not current Bybit verification.
- KINGS health reported PEIR `CONNECTED`, one signal published, and one
  lifecycle snapshot published.
- PEIR `/metrics` returned HTTP 200 with execution mode `DISABLED`, kill switch
  `CLOSED`, `enabled=false`, and zero execution requests. PEIR `/health`
  returned the expected HTTP 503 because portfolio limits and market-data keys
  were intentionally absent; this was not treated as a production health pass.
- Smoke databases: KINGS integrity `ok` with one signal, one scan run, and zero
  trades; PEIR integrity `ok` with one new KINGS signal, one lifecycle snapshot,
  and zero orders for `kings:1:g1:r1`.
- Both services were stopped gracefully; final listeners on ports 8080 and
  8185 and Python process count were zero.
- Status: `TESTED` / `SIMULATED` only. No real KINGS secret, exchange
  credential, deployment, or live/demo order was used.

## Current status

- Implemented and tested locally in the detached integration worktree.
- Bybit migration is implemented and covered by local mocks/unit tests; live
  Bybit connectivity is not verified because the host preflight could not make
  outbound connections.
- Not merged into the dirty KINGS worktree.
- Not deployed.
- Not connected to real KINGS credentials or a production/demonstration bot
  runtime.
- PEIR remains paper-only with execution disabled.

## Next gate

Before enabling the connector in a real KINGS runtime, provide an approved
protected KINGS HMAC secret file and a loopback/private-network PEIR endpoint,
then run the documented acceptance checks with `PEIR_ENABLED=1` while keeping
PEIR execution disabled. No exchange credentials or order permissions are
needed for the intake rehearsal.
