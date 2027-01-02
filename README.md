# KINGS V1.2 — Oracle-ready trading intelligence bot

KINGS is an independent signal-generation and trade-management service for **NEARUSDT and AAVEUSDT Binance USDⓈ-M perpetuals only**.

## What this project does

- Scans only NEARUSDT and AAVEUSDT.
- Uses completed **4-hour candles only** for technical decisions.
- Runs an hourly scan (configurable by `SCAN_INTERVAL_SECONDS`; default 3600).
- Screens long and short candidates independently.
- Evaluates first-touch POIs, breakout/retest and continuation/retest opportunities.
- Builds a risk-defined plan only when the structural stop, target runway and reward/risk checks pass.
- Stores signals, user-confirmed live trades and lifecycle events in SQLite.
- Tracks MFE, giveback and remaining target runway when price observations are available.
- Sends Telegram notifications when configured.
- Sends a persisted hourly review after each successful scheduled scan, showing active/watching setups, current price versus entry, and manual pending-order guidance.
- Exposes a small authenticated HTTP API, liveness endpoint and scan-readiness endpoint.
- **Never places, modifies or cancels exchange orders.** Execution remains manual.

## Important strategy boundary

This is a deterministic, rules-based reconstruction from the KINGS requirements and history available to ChatGPT. It is not a recovery of a previously existing private source-code repository. The strategy is deliberately transparent and conservative. Its setup grades are rule-based labels, not statistically calibrated win probabilities. Validate it in observation/paper mode before relying on its signals.

## Oracle Cloud VM deployment

KINGS is packaged as a Docker service. For the Oracle VM deployment, use a persistent Docker volume mounted at `/data`; never store the SQLite database only in the container filesystem.

1. Back up any existing KINGS SQLite database and current deployment directory before replacing code.
2. Copy this project to the Oracle VM and create a root-readable, owner-restricted environment file (for example `/opt/kings/.env`, mode `600`). Do not commit or paste secrets into source files.
3. Configure the environment variables below. Keep `KINGS_MODE=observe`; the application has no exchange order-execution implementation in any mode.
4. Build the image: `docker build -t kings:v1.2 .`
5. Create a persistent volume only if one does not already exist: `docker volume create kings-data`.
6. Start the service with the existing persistent volume and Docker init reaper: `docker run -d --init --name kings --restart unless-stopped --env-file /opt/kings/.env --mount source=kings-data,target=/data -p 127.0.0.1:8080:8080 kings:v1.2`.
7. Verify `GET /live`, then wait for `GET /ready` to return HTTP 200 after the first completed scan. Until then `/ready` returns HTTP 503. Check `/health` for stream and market-monitor state.
8. If remote API access is required, place it behind a TLS reverse proxy and restrict access to the admin routes. Do not expose the admin API directly to the public internet.
9. Run `python scripts/provider_preflight.py` to check Binance REST plus each enabled optional provider. Run `python scripts/provider_preflight.py --telegram-test` only when you explicitly want one test message sent to the configured Telegram chat.
10. Confirm `/health` shows both Binance WebSocket connections healthy and that `market_monitor.last_event_at` advances. The readiness check confirms successful REST scans; it does not replace stream verification.

If an existing named Docker volume contains the production database, reuse that exact volume name. Do not create a new empty volume as a substitute. The included `railway.json` is retained for optional Railway compatibility; it is not required for Oracle VM deployment.

The `--init` option is required for this deployment. It provides a small PID 1
reaper that collects exited child processes and prevents zombie accumulation.

Recommended variables:

| Variable | Required | Default |
|---|---:|---|
| `KINGS_MODE` | No | `observe` |
| `BINANCE_BASE_URL` | No | `https://fapi.binance.com` |
| `SCAN_INTERVAL_SECONDS` | No | `3600` |
| `KINGS_DB_PATH` | No | `/data/kings.sqlite3` |
| `KINGS_API_TOKEN` | Yes for admin API | unset |
| `TELEGRAM_BOT_TOKEN` | No | unset |
| `TELEGRAM_CHAT_ID` | No | unset |
| `BLOCKMETRIC_ENABLED` | No | `false` |
| `BLOCKMETRIC_API_KEY` | Recommended | unset |
| `BLOCKMETRIC_ALLOW_KEYLESS` | No | `false` |
| `BINGX_ENABLED` | No | `false` |
| `MIN_REWARD_RISK` | No | `1.8` |
| `MAX_SIGNAL_AGE_HOURS` | No | `12` |
| `LOG_LEVEL` | No | `INFO` |

`KINGS_MODE=observe` is the deployment marker. The application has no exchange order-placement implementation or execution-mode switch; it never sends orders to Binance in any mode.

## API

- `GET /live` — process liveness.
- `GET /ready` — readiness based on a recent fully successful scan for both allowed symbols; returns HTTP 503 until ready.
- `GET /health` — combined health and readiness snapshot; returns HTTP 503 until the latest scan is fully successful.
- `GET /` — service identity.
- `POST /admin/scan` — trigger a scan; requires `X-Kings-Token`.
- `GET /admin/signals` — recent signals; requires token.
- `GET /admin/trades` — registered live trades; requires token.
- `POST /admin/trades` — register a user-confirmed live trade; requires token.
- `POST /admin/trades/{trade_id}/events` — append a user-confirmed event; requires token.

The trade registration and event endpoints accept an optional `Idempotency-Key`
header. Reuse the same key when retrying the same request; reusing it with
different trade or event data is rejected. A `source_signal_id`, when supplied,
must refer to a signal with the same symbol and side as the confirmed trade.
Confirmed closure events require the actual exit price; KINGS does not infer
fills or realized P&L from a market-price touch.

Example register-live-trade payload:

```json
{
  "symbol": "AAVEUSDT",
  "side": "SHORT",
  "entry_price": 93.5,
  "quantity": 1.0,
  "stop_price": 95.2,
  "targets": [90.74, 89.78, 88.89],
  "source_signal_id": null,
  "notes": "User confirmed exchange fill"
}
```

Only submit a trade after it is actually filled. A market-price touch is not proof of a fill.

## Trade history recovered from available KINGS chat context

The following facts are embedded in `historical_ledger.json` as historical records, not active positions:

- 9 Dec 2026: AAVE short orders, 5 AAVE at $93.50 and 1 AAVE at $92.50, user-confirmed filled and closed profitably. Exact exit prices and realized P&L were not available; they are intentionally left unknown.
- 10 Dec 2026: AAVE short was reported filled/open, with average fill and quantity not confirmed in the available record. A later user update described the active position as only the AAVE short and said the long order was not placed. This is a historical snapshot, not proof it remains open now.
- 10 Dec 2026: An AAVE long idea at $89.95–$90.30 with $89.25 stop and targets $92.08/$93.76/$94.74 was invalidated for reconsideration after evidence of lows near $87.18. The proposed $88.82 stop was considered insufficiently protective. No order was placed.
- 9 Dec 2026: AAVE short plan $92.50–$93.50, stop $95.00, targets $89.20/$87.18/$85.34.
- 9 Dec 2026: NEAR short pending idea $2.980–$3.040, stop $3.100, targets included $2.706 and $2.654; the remaining exact ladder and outcome were not recovered.

Do not infer current exposure from these records. Confirm live positions with the user or a future authorized read-only exchange integration.

## KINGS operating rules

- Instrument allowlist is hard-coded to NEARUSDT and AAVEUSDT.
- Technical analysis is completed 4H candles only. Live ticker is used only for current price/approach context.
- Long and short candidates are assessed independently; neither direction is automatically vetoed by a broad directional narrative.
- First-touch plans can be published before price reaches a verified POI. Do not add unnecessary confirmation after the zone has already passed validation.
- Retests and continuation entries are separate candidate methods.
- No chasing: if the entry zone has been left and the first target/runway has been consumed, mark the opportunity missed/stale.
- Structural invalidation comes before stop selection and sizing. Never tighten a stop simply to manufacture a better R:R.
- Compare tight stop, structurally protected stop and rejection if the protected stop destroys trade geometry.
- Numerical target room and reward/risk must be checked.
- Every confirmed live trade should receive a management assessment each scan: current price, MFE, best favourable price, absolute giveback, percentage of MFE surrendered, target progress, and a reasoned HOLD / REDUCE REVIEW / TIGHTEN REVIEW / BREAKEVEN REVIEW / EXIT REVIEW recommendation.
- Do not default to HOLD solely because the original stop has not been touched.
- Preserve runner potential: partial profit-taking must not automatically close the entire position. The user decides and confirms actual exits.
- Alerts: new signal, approaching entry, entry-zone touch observed, user-confirmed fill, TP1/TP2/TP3, stop, invalidation, expiry and closure.
- Hourly signal reviews distinguish an unreached entry, an observed entry-zone touch, a price that has moved through the zone, and a setup no longer requalified by the latest scan. KINGS cannot inspect or cancel exchange orders; users must confirm fills and manage pending limits manually.
- Price touch is not a fill. Only user confirmation or authorized private execution records can establish a live fill.
- Post-stop: close the exact lifecycle and independently rescan both directions; no revenge trading.
- Missed-opportunity audit: classify a miss only when evidence supports it (untracked zone, over-filtering, missing retest review, stale data, schedule latency or user placement delay).
- No invented probabilities, fills, quantities, fees, P&L or performance.
- All timestamps are UTC internally; reports include Africa/Lagos local time.

## Security

Never commit `.env`, exchange credentials, Telegram tokens or provider secrets. KINGS uses public Binance market data only. Admin routes require `KINGS_API_TOKEN`. Supply secrets through the Oracle service environment, not source control.

## Independent KINGS Edge Engine

The Edge Engine is a separate observation-only process for KINGS. Its recurring
container input is an owner-approved PEIR JSON/JSONL export on a read-only
mount; it writes only to its own evidence database and report volume. It does not import `manager`, `strategy`,
execution, credential, or deployment code. It cannot place, modify, or cancel
orders, and its reports never rewrite KINGS rules or risk limits.

The worker runs an immediate pass and then a bounded single-flight pass every
`KINGS_EDGE_INTERVAL_SECONDS` (default `300`). Failed passes are recorded and
the worker waits for the next scheduled pass; it does not create retry storms.
Reports use atomic `edge-refiner-latest.json` and `edge-refiner-latest.md`
files by default so higher-frequency operation does not create unbounded
report-file buildup. The append-only `refiner_runs` table retains bounded run
health history.

Phase 2A runs in the approved local-Docker operating mode: KINGS-only,
read-only PEIR JSON/JSONL export, five-minute bounded single-flight collection,
separate Edge evidence volume, and 30-day local retention. Each export record
is contract-validated, raw-hashed and stored with provenance, source-cursor,
duplicate and conflict audit records. The worker fails closed when the export
is missing or invalid. It has no PEIR write path, order path, strategy/config
writer, or automatic recommendation path.

Calibration is descriptive and evidence-gated. It keeps confirmed and paper
outcomes separate, reports sample size, Wilson 95% win-rate bounds, gross R
expectancy when the source contains enough risk fields, profit factor, maximum
drawdown, and LONG/SHORT coverage. It does not produce a live probability,
claim profitability, or change a strategy automatically.

See `EDGE_REFINER_RUNBOOK.md` for the one-shot and separate-container
deployment commands. The Edge Engine should be deployed only after its image,
health endpoints, read-only PEIR export mount, separate writable evidence
volume, preflight, and latest successful pass have been verified locally.

## KINGS V1.1 strategy and context expansion (implementation status)

The 4H strategy retains the original first-touch demand/supply and breakout/
breakdown retest methods. It now also screens an independent countertrend
liquidity-sweep reclaim/rejection pattern and an initial EMA20 reclaim/loss
reversal pattern. A countertrend setup is not automatically vetoed by the
prevailing 4H EMA regime. These are rule-based candidate screens, not
statistically validated signals; paper testing and further calibration are
required before production reliance.

The manager requests completed 1H, 1D, 3D, 1W and 1M Binance candles and
reports their EMA20 regime as context. The 4H timeframe remains the primary
setup engine. An independent swing generator now also screens completed 1D
structure for multi-day demand and supply pullbacks, with daily ATR-based
structural stops and staged targets. The General Manager compares trend,
countertrend recovery, reversal and swing assessments. Opposing LONG and SHORT
candidates are retained and surfaced as conflicts for manual review; the
top-ranked candidate is not an execution instruction. Swing setups are
rule-based and require forward observation/backtesting before their quality
can be statistically assessed. The reversal engine remains an initial trigger,
not proof of a confirmed macro trend change.

## Future ecosystem integration contract

`kings.integrations.contracts` defines a versioned, allowlisted, freshness-
checked liquidation-intelligence payload contract for the future Hammer
adapter. It does not connect to Hammer yet. No Hammer endpoint, credentials or
production payload have been provided, so Hammer intelligence is not used to
rank or authorize trades at this stage. KINGS retains independent decision
authority and manual-only execution.


## Optional read-only market-data providers

KINGS can optionally instantiate Blockmetric and BingX adapters during manager
scans. They are disabled by default and expose no account, order, trade-placement
or withdrawal methods.

- `BLOCKMETRIC_ENABLED=true` and `BLOCKMETRIC_API_KEY` (server-side secret).
  The manager requests a coin-filtered 24-hour liquidation summary for each
  allowed symbol. It validates the documented `longUsd`, `shortUsd` and
  `updatedAt` fields and the full 24-hour/hourly coverage when the last
  liquidation event is older than the short freshness window. It applies a
  bounded +/-2 corroboration adjustment only when total liquidation volume is
  at least USD 100,000 and one side is at least 1.5 times the other. This is
  not a standalone signal trigger. Keyless
  access is disabled unless `BLOCKMETRIC_ALLOW_KEYLESS=true`; keyless use has
  strict daily quotas and requires attribution (`Data by Blockmetric`).
- `BINGX_ENABLED=true`. Public premium-index and open-interest endpoints are
  requested for each allowed symbol; no BingX API key is required for these
  public market-data endpoints. A small funding-rate ranking adjustment is
  applied only when the documented symbol, `time` or `updateTime` timestamp
  and `lastFundingRate` field validate and the data is fresh. Open-interest
  values are separately checked for symbol, positive quantity and freshness. Missing, stale,
  malformed or mismatched data produces a neutral adjustment. This is a
  corroboration/tie-breaker only, not an independent trade trigger.

Provider failures do not stop the Binance technical scan. Provider health is
reported separately. No live provider account connection has been verified by
this source package alone.

## Cross-provider consensus validation (V1.2 addition)

`kings.consensus` evaluates two distinct directional intelligence domains:
BingX funding-rate crowding and Blockmetric liquidation imbalance. Each domain
contributes at most one vote. BingX open interest is participation context only,
not a directional vote. Provider adapters must first pass their existing schema,
symbol and freshness validation; missing, stale, malformed or neutral evidence
is excluded.

Consensus reports supporting/opposing domains, coverage, agreement ratio, strength
and a bounded ranking adjustment (maximum +/-3.2 points). One provider alone is
LIMITED; strong corroboration requires both independent domains to agree.
Conflicting evidence is labelled MIXED and reduces the net adjustment. The score
is a heuristic ranking modifier, not a calibrated win probability. Consensus never creates a trade, suppresses a technical candidate,
changes the independent long/short, countertrend, reversal or swing engines, or
replaces General Manager arbitration. Binance technical structure remains the
primary source of candidate eligibility. The consensus result is included in
scan output and signal notifications.

## Live price observation

The existing Binance market stream now forwards one-second mark-price updates
into a separate observer. It alerts when a stored signal entry zone or
structural invalidation is touched, and when a user-registered open trade's
stop or target price is observed. It deliberately does not report TP/SL events
for an unfilled signal. Touch alerts are persisted and deduplicated. `/health`
exposes event count, last event time, observed source-to-receipt delay and
notification failures.
They explicitly do not establish order fills, stop execution or TP execution;
only user-confirmed trade events establish those facts. The stream observer
uses mark-price updates rather than every aggTrade tick to avoid unnecessary
SQLite work.

## Remaining integration work

- Hammer REST/WebSocket adapter and production payload contract; Hammer is not
  assumed to be live or available.
- Forward/out-of-sample calibration of the implemented independent daily swing
  generator, consensus weighting and manager arbitration.
- End-to-end continuous monitoring has not been verified against a live Binance stream and Telegram destination; local unit tests cover event observation and deduplication only.
- Deployment-specific health/readiness, persistent-volume and alert-delivery
  verification on the Oracle host.
# Trade outcome reporting and Telegram dashboard

Trade outcomes are recorded only through explicit confirmed trade events in the authenticated admin API. Observed market-price touches remain informational and are never treated as fills. Use `TP1_PARTIAL_CONFIRMED`, `TP2_PARTIAL_CONFIRMED`, or `TP3_PARTIAL_CONFIRMED` with both `price` and `quantity` for partial exits; use `BREAKEVEN_STOP_CONFIRMED`, `STRUCTURAL_SL_CONFIRMED`, or a confirmed TP event for closure attribution. `GET /admin/performance` returns SQLite-derived outcomes and pair/side/engine breakdowns.

Actionable Telegram signals include inline dashboard buttons. Callback navigation defaults to outbound long polling (`TELEGRAM_UPDATES_MODE=polling`), so it works without a public webhook URL. Set `TELEGRAM_UPDATES_MODE=webhook` only when a public HTTPS `/telegram/webhook` endpoint is registered with Telegram using `TELEGRAM_WEBHOOK_SECRET`. Callbacks are restricted to the configured `TELEGRAM_CHAT_ID`; neither mode places exchange orders.

Transient Telegram messages (hourly opportunity reviews, expired opportunities,
observed entry touches and entry-approaching notices) are scheduled for deletion
24 hours after delivery. When a new hourly review is successfully sent, earlier
tracked reviews in that chat are scheduled for deletion five minutes later.
Actionable signals, confirmed-trade messages and dashboard interactions are not
included. KINGS retains structured signal lifecycle and confirmed-trade records
in SQLite for audit and strategy analysis; the scheduled deletion removes only
the Telegram chat copy and its short-lived deletion metadata. The automatic
policy applies to messages sent after this feature is deployed. Telegram permits
bots to delete their own outgoing messages within 48 hours.
