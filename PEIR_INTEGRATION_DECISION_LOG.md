# KINGS -> PEIR local integration decision log

Date: 2026-12-29
Active branch: `codex/kings-blofin-peir-integration-20261229`

## Source boundaries

- KINGS integration worktree: `C:\Users\user\Documents\KINGS BOT\KINGS-local-integration-20261229`
- GitHub repository: `https://github.com/raj-ola/KINGS-BOT.git`
- Pinned KINGS source baseline: `origin/feat/kings-full-development` at
  `16aab00` (`Add Python 3.12 regression and Docker CI`).
- The pre-existing dirty worktree at
  `C:\Users\user\Documents\KINGS BOT\OLD KINGS-BOT` was not modified,
  reset, overlaid, or used as the integration source.
- PEIR remains pinned to GitHub `raj-ola/PEIR` main at
  `8544625288f8c2b9d0afa383fc718bb56924a9`.

## BloFin venue decision

- KINGS now uses BloFin Demo public market data for NEARUSDT and AAVEUSDT.
- KINGS internal symbols map explicitly to BloFin `NEAR-USDT` and `AAVE-USDT`.
- REST uses the configured BloFin Demo root and `/api/v1/market/tickers`,
  `/api/v1/market/books`, and `/api/v1/market/candles` endpoints.
- WebSocket uses the configured public Demo root with `books` and `tickers`
  subscriptions. The `books` snapshot and `prevSeqId`/`seqId` updates are
  normalized into the existing local sequence-checked order-book contract.
- BloFin REST books do not provide a sequence ID. They are retained as a
  read-only diagnostic adapter only; synchronized books use WebSocket
  snapshots, and recovery reconnects the public books feed for a fresh
  authoritative snapshot.
- BloFin's current candle response contains OHLC, volume fields, and a
  completion flag. The adapter also accepts the shorter documented OHLC plus
  completion form without mistaking the completion flag for volume.
- The supplied external `KINGS-BLOFIN-DEMO.env` was not copied, committed,
  logged, or loaded by the observe-only KINGS process. Public market data does
  not require those credentials, and no private account or order path exists.
- Obsolete venue-specific account, stream, and preflight files were removed.

## PEIR boundary

- KINGS remains an independent signal-generation and manual-execution-only
  service.
- The PEIR publisher is disabled by default (`PEIR_ENABLED=0`).
- When explicitly enabled, KINGS sends only authenticated paper signal and
  complete lifecycle envelopes; it never sends exchange orders.
- KINGS now idempotently registers current active/watch signal revisions at
  startup and filters lifecycle snapshots to revisions accepted by the active
  PEIR ledger. This prevents legacy local signal rows from blocking a clean
  PEIR handoff with `lifecycle.signal_not_found`.
- PEIR execution remains disabled and no live or Demo order was placed.

## Verification

- BloFin-focused unit and contract tests: **43 passed** before the final
  live-payload compatibility correction; the final full suite below includes
  that correction.
- Final KINGS full suite: **185 passed**, one existing Starlette/httpx
  deprecation warning.
- `compileall -q kings tests scripts`: verified with exit 0.
- `git diff --check`: verified with exit 0.
- Read-only BloFin Demo REST preflight: **PASS** for both symbols, including
  179 completed 4H candles each. Optional providers and Telegram test were not
  requested.
- Read-only BloFin public WebSocket smoke: **PASS**. Both books feeds and the
  ticker feed connected; normalized depth and last-price events arrived with
  zero reconnects and zero dropped events during the smoke.
- KINGS service smoke on loopback with a disposable SQLite path: `/live`,
  `/ready`, and `/health` returned HTTP 200; both local books reached `SYNCED`
  and both public feeds were `CONNECTED`. PEIR was disabled. Notification
  failures were observed because Telegram was not configured; this does not
  affect the market-data or order-book result.
- The service stopped gracefully and the smoke was observation-only.

## Current status

- BloFin migration is implemented and tested in this clean integration
  worktree.
- Not merged into the dirty KINGS worktree.
- Not deployed.
- No exchange credentials were loaded by the smoke process, and no order path
  was enabled.
- PEIR remains paper-only with execution disabled.

## Next gate

Review and approve this branch, then perform any PEIR-enabled loopback
acceptance rehearsal with a protected KINGS HMAC secret and a private PEIR
endpoint. Keep PEIR execution disabled. Deployment remains a separate
approved step.
