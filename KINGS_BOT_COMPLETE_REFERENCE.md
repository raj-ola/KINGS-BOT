# KINGS Bot — Complete Architecture and Source Reference

Generated from the current working tree at `/opt/kings/development/kings-v1.2.1`.

This document is a human-readable companion to the exact source snapshot
`kings-bot-v1.2.1-source-snapshot.tar.gz` in the same directory. It describes
what is verified in the code currently present; it does not claim behavior that
is not implemented or tested.

## 1. Executive summary

KINGS is a Python 3.12-compatible, FastAPI-based trading-intelligence and trade
management service for Binance USDⓈ-M perpetual market data. It is restricted
to `NEARUSDT` and `AAVEUSDT`, uses completed candles for technical analysis,
stores signals and user-confirmed trade records in SQLite, and can notify an
operator through Telegram.

KINGS is observation-only and manual-execution-only. It has no exchange order
placement, amendment, cancellation, account, withdrawal, or private exchange
API implementation. A market-price touch is never treated as proof of a fill.
Only an explicit user-confirmed trade event or an authorized admin API request
establishes a live trade or realized outcome.

Primary runtime components:

1. FastAPI application and lifespan-managed background tasks.
2. `KingsManager`, which orchestrates scanning, persistence, lifecycle updates,
   trade management, notifications, and health state.
3. Binance public REST market data for tickers and completed candles.
4. Binance public WebSocket streams for mark-price observation and local order
   books.
5. Deterministic technical strategy and independent assessment engines.
6. Optional read-only BingX and Blockmetric corroboration providers.
7. SQLite persistence at `/data/kings.sqlite3` by default.
8. Telegram polling or authenticated webhook operator UI.

## 2. Scope and hard boundaries

### Instruments

The allowlist is hard-coded in `kings/models.py`:

```text
NEARUSDT
AAVEUSDT
```

### Timeframes

- Primary setup generation: completed 4-hour (`4h`) candles.
- Higher-timeframe context: completed `1h`, `1d`, `3d`, `1w`, and `1M`
  candles.
- Independent multi-day swing generation: completed `1d` candles.
- Live ticker and mark price: context/observation only; they do not replace
  completed-candle technical decisions.

### Execution boundary

- Binance access is public market-data access only.
- KINGS does not know whether a pending order filled unless the operator says
  so through Telegram or the authenticated API.
- KINGS does not submit or manage exchange orders.
- The environment variable `KINGS_MODE=observe` is the deployment marker; there
  is no hidden execution mode that places orders.

### Data-quality boundary

- Invalid, stale, malformed, mismatched, or unavailable optional-provider data
  is excluded or made neutral.
- Optional-provider failure does not stop the core Binance technical scan.
- Scores and grades are heuristic rule labels, not calibrated win
  probabilities.
- Historical qualitative records in `historical_ledger.json` are not a live
  position ledger and must not be used as current exposure or performance
  evidence.

## 3. Runtime architecture

```text
                         ┌────────────────────────┐
                         │ FastAPI / Uvicorn       │
                         │ kings.app               │
                         └───────────┬────────────┘
                                     │ lifespan
             ┌───────────────────────┼────────────────────────┐
             │                       │                        │
             ▼                       ▼                        ▼
       scheduled scan         Telegram polling/webhook   retention sweep
             │                       │                        │
             └───────────────┬───────┴────────────────────────┘
                             ▼
                    ┌──────────────────┐
                    │ KingsManager     │
                    │ orchestration    │
                    └───────┬──────────┘
                            │
       ┌────────────────────┼─────────────────────┐
       ▼                    ▼                     ▼
 Binance REST       OrderBookController      optional providers
 candles/ticker     WebSocket + local book    BingX / Blockmetric
       │                    │                     │
       └────────────────────┼─────────────────────┘
                            ▼
                 strategy + liquidity + consensus
                            │
                            ▼
                 independent engines / GM ranking
                            │
              ┌─────────────┴──────────────┐
              ▼                            ▼
       SQLite Store                   Telegram notifications
       signals/trades/events          dedupe + retention
```

### Application startup

`kings.app` creates one process-level `KingsManager`. During FastAPI lifespan:

1. The manager initializes storage and starts the order-book controller.
2. A scheduler starts and runs `manager.scan()` immediately, then sleeps for
   `SCAN_INTERVAL_SECONDS` (default 3600; minimum 300).
3. Telegram polling starts when `TELEGRAM_BOT_TOKEN` is configured and
   `TELEGRAM_UPDATES_MODE=polling`.
4. Telegram retention cleanup starts when both Telegram token and chat ID are
   configured.
5. Shutdown cancels background tasks and closes the manager, clients, and
   database.

Readiness is intentionally different from liveness. `/live` only means the
process responds. `/ready` and `/health` remain HTTP 503 until a recent scan
has completed successfully for both allowed symbols.

## 4. End-to-end scan flow

For each allowed symbol, `KingsManager.scan()` performs this sequence:

1. Fetch completed 4H candles and the current ticker from Binance REST.
2. Fetch completed higher-timeframe context (`1h`, `1d`, `3d`, `1w`, `1M`).
3. Run `strategy.analyze()` for independent 4H candidates.
4. Fetch completed daily candles and run `strategy.analyze_swing()` for
   independent daily swing candidates. Swing failure is isolated and does not
   destroy the 4H result.
5. Read a fresh local order book and aggregated depth when available.
6. Run liquidity assessment for every candidate. Missing liquidity is neutral
   and does not erase a valid technical candidate.
7. Query enabled optional providers and validate their payloads, symbols, and
   freshness.
8. Convert BingX funding and Blockmetric liquidation evidence into bounded
   directional context.
9. Evaluate cross-provider consensus. It is advisory only and cannot create,
   suppress, or veto a technical candidate.
10. Attach candidate-specific provider evidence and ask `GeneralManager` to
    rank independent candidates.
11. Persist each signal through lifecycle-aware storage. Existing signals may
    be refreshed, materially updated, reopened, marked stale, or left
    unchanged.
12. Send deduplicated signal/lifecycle notifications when required.
13. Keep absent-but-still-relevant signals watchable instead of automatically
    invalidating them.
14. Compare current price with entry zones, structural invalidation, TP1 room,
    and signal age to update opportunity lifecycle.
15. Manage user-confirmed open trades using observed price data, reporting MFE,
    giveback, target progress, and a review recommendation.
16. Emit edge-review notifications when confirmed-trade data suggests a recent
    edge has weakened; no strategy rule is automatically changed.
17. Persist a scan run summary and archive eligible terminal opportunities from
    prior months.

The returned scan result contains per-symbol context, candidates, provider
status, consensus, General Manager ranking, liquidity, lifecycle counters,
errors, and notification failures.

## 5. Strategy architecture

### Technical primitives

`kings.strategy` implements:

- EMA calculation.
- ATR calculation.
- Pivot high/low detection.
- Reward/risk calculation.
- Candidate geometry and chase/runway rejection.

Candidates require valid side-specific geometry, a first target with at least
`MIN_REWARD_RISK` reward/risk (default 1.8), and enough price runway. A long
stop must be below entry and targets above entry. A short stop must be above
entry and targets below entry.

### 4H candidate families

The implemented 4H analyzer independently screens:

- Demand first touch.
- Supply first touch.
- Breakout/retest long.
- Breakdown/retest short.
- Countertrend liquidity-sweep reclaim long.
- Countertrend liquidity-sweep rejection short.
- Initial trend-reversal EMA20 reclaim long.
- Initial trend-reversal EMA20 loss short.

The exact geometric rules are in `kings/strategy.py`; the source snapshot is
the authoritative copy. A prevailing EMA regime does not automatically veto a
countertrend setup. First-touch, retest, continuation, countertrend, and
reversal candidates remain distinguishable by method.

### Daily swing generation

`analyze_swing()` independently screens completed daily structure for:

- `SWING_1D_DEMAND_PULLBACK` long candidates.
- `SWING_1D_SUPPLY_PULLBACK` short candidates.

Daily ATR defines structural risk and staged targets. Higher-timeframe context
helps score the swing candidate but does not relabel a 4H candidate as a swing
candidate.

### General Manager

`kings.engines` has four independent assessments:

- `TREND_FOLLOWING`: 4H demand/supply and break-retest methods.
- `COUNTERTREND_RECOVERY`: 4H sweep/reclaim or sweep/rejection methods.
- `TREND_REVERSAL`: initial 4H EMA20 reclaim/loss methods.
- `SWING`: independently generated `SWING_*` daily candidates.

The General Manager assigns a bounded heuristic score using technical R:R,
engine bonus, and candidate-specific intelligence adjustment. It retains
opposing long/short candidates as conflicts for manual review. The top-ranked
candidate is not an order instruction.

## 6. Optional intelligence and consensus

### BingX

`BingXSwapClient` uses public market-data endpoints for premium index, open
interest, ticker, and klines. Funding data can provide a small bounded ranking
adjustment only after symbol/timestamp/freshness validation. Open interest is
participation context, not a directional vote.

### Blockmetric

`BlockmetricClient` can request coin-filtered liquidation summaries. The
adapter validates the documented long/short USD totals, timestamp, and
coverage. A bounded corroboration adjustment is allowed only when the volume
and imbalance thresholds are met. Keyless access is disabled by default.

### Contract and consensus

`kings.integrations.contracts.LiquidationIntelligence` is a versioned,
allowlisted, freshness-checked contract for future liquidation intelligence,
including a future Hammer boundary. Hammer is not connected.

`kings.consensus.evaluate_cross_provider_consensus()` gives at most one vote to
each independent domain:

- BingX funding crowding.
- Blockmetric liquidation imbalance.

Both domains agreeing can be `STRONG`; one available domain is `LIMITED`; a
disagreement is `MIXED`; no valid directional evidence is `NONE`. The ranking
adjustment is bounded to +/-3.2 points and has policy
`ADVISORY_ONLY_NO_TECHNICAL_VETO`.

## 7. Market streams and local order books

`kings.binance_streams.BinanceStreamClient` manages Binance combined streams
for the restricted symbols, reconnecting after connection failures and
tracking stream health.

`kings.orderbook.LocalOrderBook` maintains bids and asks with update-sequence
validation, buffering, snapshot loading, uncrossed-book validation, spread,
depth, and invalidation states.

`kings.orderbook_controller.OrderBookController` coordinates:

- REST depth snapshots.
- Buffered WebSocket depth events.
- Snapshot/event bridging by update ID.
- Retry and resynchronization.
- Five-second staleness invalidation.
- Startup synchronization with a bounded wait.

The manager uses local book/depth data only when the book is synchronized and
fresh. If the book is unavailable, technical scans continue with neutral
liquidity context.

The same market stream forwards one-second mark-price events to the manager's
observer. The observer persists/deduplicates:

- Signal entry-zone touches.
- Signal structural-invalidation touches.
- Open-trade stop touches.
- Open-trade target touches.

These events are observations only. They never establish fills, stop execution,
target execution, or realized P&L.

## 8. Persistence model

`kings.storage.Store` owns a thread-locked SQLite connection and performs schema
creation, migrations, validation, lifecycle transitions, idempotency, reporting,
and retention bookkeeping.

Default database: `/data/kings.sqlite3`.

### Main tables

- `signals`: signal generations, candidate payload, lifecycle state, alert
  timestamps, opportunity identity, and outcome fields.
- `trades`: user-confirmed trades, entry/stop/targets, quantity, source signal,
  status, outcome, P&L, and update timestamps.
- `trade_events`: confirmed fill, partial, stop, target, breakeven, revision,
  and closure events.
- `scan_runs`: scan start/end, status, and serialized summary.
- `market_touch_events`: deduplicated observed price touches by owner,
  generation, and event type.
- `signal_events`: lifecycle/audit history for signal generations.
- `notification_deliveries`: notification claim, pending, sent, and retry state.
- `telegram_message_retention`: transient Telegram message deletion schedule.
- `telegram_updates`: processed Telegram update IDs for duplicate protection.
- `opportunity_outcome_archive`: compact archive for prior-month terminal
  opportunity metrics.

### Signal lifecycle concepts

Signals are keyed by symbol, side, method, and setup/POI identity rather than
being blindly inserted on every scan. Storage distinguishes new, refreshed,
materially changed, reopened, unchanged, stale, and terminal outcomes. A newer
candle may reopen an eligible opportunity; an older candle cannot replace newer
opportunity data.

Signals can be `ACTIVE` or `WATCHING` while still relevant, and may become
invalidated, expired, missed/stale, or terminal according to structural price,
runway, and age rules.

### Trade integrity

- Symbols, side, finite numeric values, stop geometry, and target ordering are
  validated.
- `source_signal_id`, when supplied, must identify a signal with matching
  symbol and side.
- `Idempotency-Key` values are persisted for trade registrations and events.
- Retrying an identical request returns the original record.
- Reusing a key with different data is rejected.
- Closure events require an actual exit price.
- Partial exits reduce remaining quantity once; repeated exact retries do not
  double-count quantity or P&L.

### Performance and edge analytics

Performance is derived from confirmed trade events, not observed price touches.
The store reports outcomes, P&L, R-based metrics, breakdowns by symbol/side/
engine, opportunity outcomes, monthly summaries, and edge-decay review data.
Fees are not invented or included unless explicitly represented by available
data.

## 9. HTTP API

The FastAPI service listens on port 8080 in the container.

### Public routes

| Method | Route | Purpose |
|---|---|---|
| GET | `/` | Service identity, symbols, timeframe, schedule, execution boundary |
| GET | `/live` | Process liveness; HTTP 200 when responsive |
| GET | `/ready` | Recent successful scan readiness; HTTP 503 until ready |
| GET | `/health` | Readiness, order-book health, and market-monitor health |
| POST | `/telegram/webhook` | Authenticated Telegram webhook when configured |

### Authenticated admin routes

Admin routes require the `X-Kings-Token` header and a configured
`KINGS_API_TOKEN`. If the token is not configured, admin routes are disabled
with HTTP 503.

| Method | Route | Purpose |
|---|---|---|
| POST | `/admin/scan` | Trigger a manual scan |
| GET | `/admin/signals` | Recent signals |
| GET | `/admin/signals/{signal_id}/history` | Signal lifecycle history |
| GET | `/admin/trades` | Trades, including confirmed history |
| GET | `/admin/performance` | Confirmed-trade performance |
| GET | `/admin/dashboard` | Combined open trades, recent trades, performance, active signals |
| POST | `/admin/trades` | Register a user-confirmed fill |
| POST | `/admin/trades/{trade_id}/events` | Record a user-confirmed trade event |

Trade routes support the optional `Idempotency-Key` header. The API sends a
Telegram notification after a persisted trade/event when Telegram is enabled;
notification failure does not undo the persisted record.

## 10. Telegram operator interface

Telegram is an authenticated operator console and notification surface, not an
exchange terminal.

### Modes

- Polling is the default when `TELEGRAM_UPDATES_MODE=polling`.
- Webhook mode uses `POST /telegram/webhook` and requires
  `TELEGRAM_WEBHOOK_SECRET` in `X-Telegram-Bot-Api-Secret-Token`.
- Only `TELEGRAM_CHAT_ID` is authorized for dashboard callbacks and commands.
- Transport logging is restricted so the bot token does not appear in logs.

### Commands

- `/start` and `/dashboard`: open the dashboard.
- `/help`: show manual logging rules.
- `/take <signal_id> <actual_fill_price> <filled_quantity>`: record an actual,
  user-confirmed fill; it does not place an order.
- `/event <trade_id> <event_type> <actual_price> [quantity]`: record an actual
  user-confirmed event.
- `/monthly YYYY-MM`: show a monthly review.

The dashboard is an in-place single-message interface with sections for main
dashboard, open trades, active signals, trade history, performance, engines,
edge review, and signal history. Callback data uses the `dash:<section>`
namespace and is restricted to short callback payloads.

Transient hourly reviews, expiry notices, and observed-touch messages are
scheduled for deletion; structured SQLite records remain for audit. Actionable
signals, confirmed-trade messages, and dashboard interactions are not included
in the transient deletion policy.

The detailed interface contract is in `TELEGRAM_UI_SPEC.md`.

## 11. Configuration contract

Settings are loaded by Pydantic Settings from environment variables and an
optional `.env` file. The real `.env` must never be committed or included in a
reference bundle.

| Variable | Default | Meaning |
|---|---|---|
| `KINGS_MODE` | `observe` | Observation/manual-execution deployment marker |
| `BINANCE_BASE_URL` | `https://fapi.binance.com` | Binance futures REST base |
| `SCAN_INTERVAL_SECONDS` | `3600` | Scheduled scan interval; minimum 300 |
| `KINGS_DB_PATH` | `/data/kings.sqlite3` | SQLite path |
| `KINGS_API_TOKEN` | empty | Admin API credential; empty disables admin API |
| `TELEGRAM_BOT_TOKEN` | empty | Telegram credential; empty disables Telegram |
| `TELEGRAM_CHAT_ID` | empty | Authorized operator chat |
| `TELEGRAM_WEBHOOK_SECRET` | empty | Webhook header secret |
| `TELEGRAM_UPDATES_MODE` | `polling` | `polling` or `webhook` |
| `BLOCKMETRIC_ENABLED` | `false` | Enable optional Blockmetric context |
| `BLOCKMETRIC_API_KEY` | empty | Blockmetric server-side secret |
| `BLOCKMETRIC_ALLOW_KEYLESS` | `false` | Explicitly allow keyless provider use |
| `BINGX_ENABLED` | `false` | Enable optional BingX context |
| `EXTERNAL_INTELLIGENCE_MAX_AGE_SECONDS` | `300` | Optional-provider freshness bound |
| `FUNDING_EXTREME_THRESHOLD` | `0.0005` | Funding crowding threshold |
| `MIN_REWARD_RISK` | `1.8` | Minimum technical TP1 R:R |
| `MAX_SIGNAL_AGE_HOURS` | `12` | Signal age limit |
| `LOG_LEVEL` | `INFO` | Application log level |

The complete non-secret template is `.env.example`.

## 12. File-by-file inventory

### Application and domain code

| File | Responsibility |
|---|---|
| `kings/app.py` | FastAPI app, lifespan, scheduler, readiness, auth, HTTP routes |
| `kings/config.py` | Environment-backed settings and validation |
| `kings/models.py` | Symbol allowlist, `Candle`, `Candidate`, UTC helper |
| `kings/manager.py` | Central scan/orchestration, lifecycle, trade monitoring, health |
| `kings/market_data.py` | Public Binance REST ticker, candles, depth snapshots |
| `kings/binance_streams.py` | Binance WebSocket stream connections and health |
| `kings/orderbook.py` | Sequence-validated local order books |
| `kings/orderbook_controller.py` | Snapshot/stream synchronization and staleness recovery |
| `kings/strategy.py` | EMA, ATR, pivots, 4H analysis, daily swing analysis |
| `kings/engines.py` | Independent engine assessments and General Manager ranking |
| `kings/consensus.py` | Bounded cross-provider consensus |
| `kings/liquidity.py` | Candidate liquidity/depth assessment |
| `kings/trade_rules.py` | Trade payload and geometry validation |
| `kings/storage.py` | SQLite schema, migrations, persistence, idempotency, analytics |
| `kings/notifications.py` | Telegram Bot API transport, fallback, send/edit/delete |
| `kings/telegram_polling.py` | Telegram `getUpdates` loop |
| `kings/telegram_ui.py` | Telegram command and callback handling |
| `kings/telegram_formatting.py` | Signal, lifecycle, dashboard, review, trade messages |
| `kings/integrations/contracts.py` | Future intelligence payload contract |
| `kings/integrations/providers.py` | Optional Blockmetric and BingX adapters |

### Operations, deployment, and reference material

| File | Responsibility |
|---|---|
| `Dockerfile` | Python 3.12 image, unprivileged runtime user, readiness healthcheck |
| `docker-entrypoint.sh` | Repairs `/data` ownership then drops to `kings` user |
| `railway.json` | Optional Railway Docker deployment configuration |
| `.env.example` | Non-secret environment template |
| `.github/workflows/ci.yml` | Compile, test, and Docker build CI |
| `scripts/provider_preflight.py` | Read-only provider and optional Telegram preflight |
| `README.md` | Product boundary, deployment, strategy, API, provider notes |
| `TELEGRAM_UI_SPEC.md` | Detailed Telegram duplication/integration contract |
| `RELEASE_AUDIT.md` | Release evidence, corrections, validation, limitations |
| `historical_ledger.json` | Qualitative historical records, not live state |
| `requirements.txt` | Runtime dependencies |
| `pyproject.toml` | Pytest configuration |

### Tests

The `tests/` directory covers API behavior, Binance streams, provider
adapters/preflight, consensus, strategy, engines, order books and recovery,
manager scans/lifecycle, storage retention/performance/integrity, liquidity,
notifications, Telegram UI/retention/formatting, live monitoring, and future
intelligence contracts.

## 13. Deployment model

The intended container deployment is:

```text
docker build -t kings:v1.2 .
docker volume create kings-data       # only if it does not already exist
docker run -d --name kings --restart unless-stopped \
  --env-file /opt/kings/.env \
  --mount source=kings-data,target=/data \
  -p 127.0.0.1:8080:8080 kings:v1.2
```

Important deployment rules:

- Reuse the existing production volume if one exists; do not replace it with
  an empty volume.
- Keep the environment file root-readable and mode 600.
- Bind locally and put any external access behind a TLS reverse proxy.
- Verify `/live`, then wait for `/ready` to return HTTP 200.
- Verify `/health` reports fresh order books and advancing market-monitor
  events.
- Run `python scripts/provider_preflight.py` for read-only checks.
- Use `--telegram-test` only when an explicit test message is intended.
- Keep `KINGS_MODE=observe`; execution remains manual.

The Docker image creates an unprivileged `kings` user. The entrypoint repairs
runtime `/data` ownership as root and then executes the application as that
user. SQLite persistence therefore depends on the mounted `/data` volume.

## 14. Verification and release evidence

The current repository contains `RELEASE_AUDIT.md`, which records the most
recent release evidence available in this working tree, including compile/test
results, API idempotency checks, persistent-volume smoke checks, readiness
behavior, and deployment limitations.

The reference bundle itself does not silently represent an external production
system as verified. Production credentials, running processes, runtime
databases, and private provider responses are not included here.

Before relying on a deployment, rerun the checks in the actual target
environment:

```text
python -m compileall -q kings tests scripts
python -m pytest -q -p no:cacheprovider
python scripts/provider_preflight.py
curl -i http://127.0.0.1:8080/live
curl -i http://127.0.0.1:8080/ready
curl -i http://127.0.0.1:8080/health
```

## 15. Known gaps and non-claims

- Hammer adapter: contract boundary exists; production adapter is not
  implemented.
- Forward/out-of-sample calibration of swing generation, consensus weighting,
  and manager ranking remains outstanding.
- Live continuity, latency, and Telegram delivery must be checked in the target
  deployment.
- No unique opportunity counts, resolved outcome rate, expectancy, profit
  factor, or drawdown should be claimed without a complete confirmed-trade
  export.
- Historical ledger entries do not prove current exposure.
- The bot cannot inspect, cancel, amend, or confirm an exchange order from
  public market data.

## 16. Exact source snapshot contents

The companion archive contains the current source snapshot, including:

- all `kings/` Python modules;
- all `tests/` Python tests;
- `scripts/provider_preflight.py`;
- Docker, Railway, CI, dependency, and environment-template files;
- README, release audit, Telegram specification, and historical ledger;
- this reference document;
- current untracked project files present in the working tree.

It intentionally excludes `.git/`, `.venv/`, `__pycache__/`, `.pytest_cache/`,
compiled Python files, a real `.env`, and runtime SQLite/database artifacts.

To unpack it elsewhere:

```text
tar -xzf kings-bot-v1.2.1-source-snapshot.tar.gz
```

The archive is a file-level snapshot, not a Git history export. The current
working tree contains pre-existing uncommitted changes; this documentation and
archive preserve that state rather than resetting or rewriting it.
