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

## Server deployment verification

- Deployed to the KINGS server `kings-vcn` from commit `2d50dd1` as image
  `kings:blofin-peir-2d50dd1`.
- The pre-deployment image remains available as
  `kings:rollback-pre-blofin-20261229`; protected environment and unit backups
  are under `/opt/kings/backups/pre-blofin-20261229-fb4ccb9/`.
- `portfolio-kings.service` is active and the new container is healthy.
- Server `/live`, `/ready`, and `/health` returned HTTP 200. Both BloFin books
  are `SYNCED`, both public/market feeds are `CONNECTED`, and dropped events
  are zero at verification time.
- Server KINGS health shows PEIR `CONNECTED`, lifecycle publication success,
  and zero current PEIR failures. PEIR metrics still show execution disabled
  with zero execution requests.
- Telegram `getMe` returned `ok=true` for the configured KINGS bot without
  exposing the token. The KINGS notification ledger contains 1,059 `SENT`
  records; no new test message was sent during this deployment.

## Current status

- BloFin migration and PEIR handoff hardening are implemented and tested in
  this clean integration worktree.
- Deployed from the clean integration branch; the dirty KINGS worktree was not
  merged, reset, overlaid, or modified.
- No exchange credentials were loaded by the smoke process, and no order path
  was enabled.
- PEIR remains paper-only with execution disabled; the server metrics show zero
  execution requests.

## Next gate

Keep the deployed service in observe/manual-execution mode and monitor the
first sustained BloFin session. The next portfolio change should remain a
separate bot integration; do not reintroduce the untouched legacy KINGS
worktree into this branch.
