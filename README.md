# KINGS V1 — Railway-ready trading intelligence bot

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
- Exposes a small authenticated HTTP API and a public health endpoint for Railway.
- **Never places, modifies or cancels exchange orders.** Execution remains manual.

## Important strategy boundary

This is a deterministic, rules-based reconstruction from the KINGS requirements and history available to ChatGPT. It is not a recovery of a previously existing private source-code repository. The strategy is deliberately transparent and conservative. Its setup grades are rule-based labels, not statistically calibrated win probabilities. Validate it in observation/paper mode before relying on its signals.

## Railway deployment

1. Create a new Railway project.
2. Add a service from this ZIP's GitHub repository (or upload the project to a repository first).
3. Add a Railway Volume mounted at `/data`.
4. Set the environment variables below.
5. Deploy. Railway uses the included `Dockerfile` and `railway.json`.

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
| `MIN_REWARD_RISK` | No | `1.8` |
| `MAX_SIGNAL_AGE_HOURS` | No | `12` |
| `LOG_LEVEL` | No | `INFO` |

`KINGS_MODE=observe` is the recommended initial deployment. The service can publish signal candidates, but it never sends orders to Binance in any mode.

## API

- `GET /health` — public health check.
- `GET /` — service identity.
- `POST /admin/scan` — trigger a scan; requires `X-Kings-Token`.
- `GET /admin/signals` — recent signals; requires token.
- `GET /admin/trades` — registered live trades; requires token.
- `POST /admin/trades` — register a user-confirmed live trade; requires token.
- `POST /admin/trades/{trade_id}/events` — append a user-confirmed event; requires token.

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

The following facts are embedded in `data/historical_ledger.json` as historical records, not active positions:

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
- Price touch is not a fill. Only user confirmation or authorized private execution records can establish a live fill.
- Post-stop: close the exact lifecycle and independently rescan both directions; no revenge trading.
- Missed-opportunity audit: classify a miss only when evidence supports it (untracked zone, over-filtering, missing retest review, stale data, schedule latency or user placement delay).
- No invented probabilities, fills, quantities, fees, P&L or performance.
- All timestamps are UTC internally; reports include Africa/Lagos local time.

## Security

Never commit `.env`, exchange credentials, Telegram tokens or Railway secrets. KINGS uses public Binance market data only. Admin routes require `KINGS_API_TOKEN`. Use Railway Variables for secrets.
