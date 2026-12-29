# KINGS V1.2 BloFin integration release audit

## Verified in this working copy

- Symbol allowlist remains NEARUSDT and AAVEUSDT only.
- BloFin Demo integration is public market-data only; no exchange
  order-placement, amendment, cancellation, account, or withdrawal code is
  present in the active KINGS path.
- REST ticker, order-book diagnostics, and completed candle parsing use
  BloFin's response envelope and explicit instrument mapping.
- BloFin public WebSocket `books` and `tickers` feeds are normalized into the
  existing market observer and sequence-validated local order-book contract.
- Order-book recovery uses a fresh public WebSocket snapshot because the REST
  book response has no sequence ID.
- PEIR signal/lifecycle handoff remains optional, authenticated, paper-only,
  and isolated from exchange execution. Startup registration and lifecycle
  filtering prevent legacy local rows from blocking a fresh PEIR ledger.
- `/live`, `/ready`, and `/health` distinguish process liveness from recent
  scan readiness and expose feed/order-book health.
- Optional intelligence-provider failures remain isolated from the core
  technical scan.

## Removed dead weight

- Removed the obsolete venue-specific stream module and tests.
- Removed the obsolete private account client and account preflight script.
- Removed all active source/config/test references to the retired venue.
- The external Demo credential file was not copied into Git or loaded by this
  public-data-only build.

## Test evidence

- Focused migration tests: 43 passed before final current-payload compatibility
  correction.
- Final full suite: **184 passed**, with one pre-existing Starlette/httpx
  deprecation warning.
- `python -m compileall -q kings tests scripts`: passed.
- `git diff --check`: passed.
- BloFin Demo REST preflight: passed for NEARUSDT and AAVEUSDT with 179
  completed 4H candles each.
- BloFin public WebSocket smoke: passed for both books feeds and tickers, with
  zero reconnects and zero dropped events in the smoke window.
- Loopback KINGS service smoke: `/live`, `/ready`, and `/health` all returned
  HTTP 200; both books synchronized; service stopped cleanly.

## Server verification

- Deployed commit `2d50dd1` to `kings-vcn` as `kings:blofin-peir-2d50dd1`.
- `portfolio-kings.service` is active and the container is healthy.
- Server `/live`, `/ready`, and `/health` returned HTTP 200; both BloFin books
  are `SYNCED`, both feeds are `CONNECTED`, and dropped events are zero at
  verification time.
- KINGS health reports PEIR `CONNECTED`, one successful lifecycle publication,
  and zero current PEIR failures.
- PEIR metrics confirm execution is disabled and execution requests remain zero.
- Telegram `getMe` returned `ok=true`; the KINGS ledger contains 1,059 `SENT`
  notification records. No new Telegram test message was sent.

## Not complete / not verified

- No live or Demo exchange order was placed; KINGS remains manual-execution
  only.
- A new Telegram test message was not sent during deployment; delivery evidence
  is the server ledger plus a read-only bot identity check.
- Forward/out-of-sample strategy calibration remains outstanding.

## Deployment gate

Do not call this production-live until the target host, persistent database
volume, protected secrets, `/ready` behavior, BloFin feed continuity, and
alert delivery have been verified there. Keep `KINGS_MODE=observe`; no
exchange execution path is authorized by this build.
