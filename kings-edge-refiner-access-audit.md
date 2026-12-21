# KINGS Edge Refiner Access Audit

Audit date: 2026-12-19 (UTC)  
Scope: read-only repository, database, container, health, and test-evidence inspection.  
Safety boundary: no source code, credentials, risk limits, live/paper configuration, orders, services, or deployments were changed. The only file created by this audit is this report, as requested.

## Status vocabulary

- **Verified** — directly observed from the checkout, database, container metadata, or a read-only endpoint.
- **Tested** — supported by a recorded test run or benchmark (not necessarily rerun during this audit).
- **Simulated/Paper** — synthetic, fixture, observation-mode, or otherwise not an exchange fill.
- **Live** — observed in the running KINGS container or its persistent database.
- **Implemented** — present in source code.
- **Deployed** — present in the currently running container image.
- **Not Verified** — the repository does not contain sufficient evidence to make the claim.
- **Recommended** — a proposed follow-up, not an implemented change.

## 1. Repository and host identity

**Verified**

| Item | Result |
|---|---|
| Absolute repository path | `/opt/kings/development/kings-v1.2.1` |
| Host/OS | `kings-vcn`; Linux 6.8.0-1071-oracle, Ubuntu 22.04 lineage, x86_64 |
| Shell | `/bin/bash` |
| Current branch | `codex/independent-edge-refinement` |
| Current checkout commit | `8622c664447dc067bc554f4d1934886bab1b2e93` |
| Remote tracking | `origin/codex/independent-edge-refinement` |
| Working tree | **Dirty**: tracked edits in `Dockerfile`, `README.md`, `RELEASE_AUDIT.md`, `kings/app.py`, `kings/storage.py`, `kings/telegram_ui.py`, `pyproject.toml`, and `tests/test_trade_integrity.py`; several untracked reference/archive files are also present. |
| Local `AGENTS.md` | **Not found** under the repository or its parent workspace. |

The dirty tree and untracked files are a release risk: they must be reconciled before any future commit or deployment. No such reconciliation was attempted here.

## 2. README, architecture, strategy, providers, and execution permissions

**Verified / Implemented** from `README.md`, `kings/`, and the running configuration:

- KINGS is a deterministic signal-generation and manual trade-management service.
- Approved universe: **NEARUSDT and AAVEUSDT only**, Binance USDⓈ-M perpetual market data.
- Authoritative technical decision timeframe: completed **4H candles**. Hourly scans (`SCAN_INTERVAL_SECONDS=3600`) provide the cadence and current-price context; an independent daily swing generator is also present.
- Candidate methods include demand/supply first touch, breakout/breakdown retest, continuation/retest, countertrend liquidity-sweep reclaim/rejection, EMA reversal, and independent daily swing demand/supply pullbacks.
- Long and short candidates are evaluated independently. The rules are deterministic labels, not calibrated probabilities.
- Required risk geometry includes structural invalidation, stop, target runway, and reward/risk checks. A market-price touch is an observation, not a fill.
- Providers: Binance public market data; optional read-only Blockmetric liquidation summaries; optional read-only BingX funding/open-interest context. LunarCrush is not used. Hammer is only a future contract and has no production endpoint/payload in this checkout.
- Provider consensus is advisory/corroborative. It cannot create or veto a technical candidate.
- Telegram notifications, hourly opportunity reviews, callback/dashboard navigation, authenticated admin API, readiness, and health endpoints are implemented.
- **Execution permission:** manual only. Source search found no exchange order-create, modify, or cancel implementation. `KINGS_MODE=observe` is set in the running container. No automatic order execution is implemented or authorized by this repository.

**Not Verified**

- A statistically durable edge, win rate, expectancy, drawdown, or net profitability. The current ledger has no confirmed closed trades.
- Hammer integration, because its endpoint, credentials, and payload contract were not provided.
- A public Telegram webhook. The documented default is outbound polling; a webhook is optional.

## 3. Evidence inventory

The production SQLite database is the primary evidence source. Counts below are **Live**, read-only observations from `/data/kings.sqlite3` at audit time.

### Signals and lifecycle

| Evidence | Location/fields | Current observation |
|---|---|---|
| Generated signal records | `signals`: `id`, `signal_key`, `symbol`, `side`, `method`, `status`, `payload`, timestamps, revision/generation, canonical/supersession links | 38 rows; all have `status=ACTIONABLE_SIGNAL`; lifecycle is 3 `ACTIVE`, 1 `WATCHING`, 24 `EXPIRED`, 10 `INVALIDATED`. |
| Accepted/qualified candidates | `signals.status`, `signals.lifecycle_status`, `signal_events` | There is no separate “accepted” ledger. Rule-qualified candidates are represented by signal rows and lifecycle events; `status` alone is not a fill or execution acceptance. |
| Rejected/invalidated/expired | `signal_events.event_type`, `signals.lifecycle_status`, `opportunity_outcome_archive` | 97 `CREATED`, 56 `EXPIRED`, 13 `INVALIDATED`, 27 `MATERIALLY_UPDATED`, 27 `REFRESHED`, 35 `REOPENED`, and 48 `WATCHING` events. Archive table currently has 0 rows. |
| Missed opportunities | Lifecycle/touch notes and `signals` snapshots | **Not Verified as a complete metric.** There is no dedicated missed-opportunity table; expiry, invalidation, entry approach/touch, stale-zone logic, and scan summaries are only indirect evidence. |
| Duplicates/revisions | `signal_events.generation/revision`, `signals.canonical_signal_id/superseded_by`, `notification_deliveries.dedupe_key` | Implemented deduplication and lineage, but no separate duplicate/near-miss adjudication dataset. |

Current market-touch evidence: 17 `ENTRY_APPROACHING`, 24 `ENTRY_ZONE_TOUCH`, and 12 `SIGNAL_STRUCTURAL_INVALIDATION_PRICE_TOUCH` events. These are **Live observations**, never confirmed fills.

### Trade outcomes

| Evidence | Location/fields | Current observation |
|---|---|---|
| Confirmed trades | `trades` | 0 rows. |
| Confirmed exits/partials | `trade_events` (`event_type`, `price`, `quantity`, idempotency key) | 0 rows. |
| Long/short outcomes | `trades.side`, `trades.outcome`, closure fields | **Not Verified:** no confirmed outcome exists for either side. |
| TP/SL/BE classification | `trades.outcome`, `trade_events`, `realized_pnl`, `remaining_quantity` | Schema and accounting code are implemented, but there is no Live sample to validate the classifications. |
| Fees/net performance | trade cost fields/report | **Not Verified / unavailable:** current edge report explicitly reports `net_metrics_available=false`; fees, funding, and slippage are not recorded in the current ledger. |

`historical_ledger.json` contains qualitative historical notes, not a complete execution ledger: exact exits, fees, quantities, and realized P&L are missing. It must not be used as proof of current exposure or performance.

### Signal content

**Verified / Implemented:** symbol, side, method/setup, entry zone, POI anchor, structural stop, targets, reward/risk, source candle close, provider context, and lifecycle snapshots are stored in `signals.payload` and `signal_events.snapshot_json`. User-confirmed trade snapshots are copied into `trades.source_signal_snapshot`.

### Freshness, providers, latency, and missing inputs

**Live / Verified:**

- `/health` returned `status=ok`, `readiness.ready=true`.
- Binance order books for both approved symbols were `SYNCED` and fresh; public and market WebSocket feeds were `CONNECTED`, reconnects `0`, dropped events `0`, and queue size `0`.
- The market monitor had processed 3,634 events, last-event delay about 326 ms, and 0 notification failures in the runtime health snapshot.
- The latest scan was `2026-12-19T06:58:54Z`; readiness was still true at audit time. `scan_runs` contains 17 `OK` and 3 `PARTIAL` rows.
- The read-only provider preflight returned overall `PASS` for Binance, Blockmetric, and BingX for both symbols. Blockmetric coverage/freshness validation passed; BingX funding was neutral (valid but non-directional). Telegram test was explicitly not requested.

**Not Verified:** complete historical latency distribution, every provider outage, all missed scans, and whether a neutral provider result should be treated as a strategy defect. Provider failures are designed to be non-blocking for the technical scan and are recorded separately.

### Alert delivery and Telegram evidence

**Implemented:** notification deduplication (`notification_deliveries`), Telegram update idempotency, callback/dashboard routes, and transient message retention/deletion (`telegram_message_retention`).

**Live database observation:** 201 delivery rows are `SENT` and 17 are `FAILED`. Retention has 17 pending rows: 3 `ENTRY_APPROACHING`, 3 `ENTRY_ZONE_TOUCHED`, 1 `HOURLY_OPPORTUNITY_REVIEW`, and 10 `OPPORTUNITY_EXPIRED`.

**Not Verified in this audit:** a new end-to-end Telegram message/callback test. The provider preflight intentionally reported `telegram_test=NOT_REQUESTED`. The 17 failed delivery rows require log/cause review before claiming perfect alert delivery.

### Paper/simulation evidence

**Simulated/Paper:** `KINGS_MODE=observe` and the repository's unit fixtures/synthetic edge benchmark do not place exchange orders. The latest recorded Docker Python 3.12 suite passed 225 tests; the synthetic edge benchmark processed 10,000 fabricated confirmed trades in about 0.407 seconds with about 55.9 MB maximum RSS. Neither establishes live profitability.

### False positives, late entries, duplicates, and near misses

**Implemented:** lifecycle snapshots, entry-approach/touch observations, structural invalidation, expiry, canonical signal lineage, notification dedupe, and hourly review language that tells users to manage pending orders manually.

**Not Verified:** a labeled false-positive set, a complete late-entry set, a user-placement-delay set, or a near-miss adjudication table. The README's “missed-opportunity audit” rules are guidance; they are not yet a measured dataset.

### Resource health, restarts, and runtime failures

**Live / Verified:**

- Container `kings` is running image `kings:v1.2.1-edge-independent-18d24ee`, `--init=true`, restart policy `unless-stopped`, bridge network, and loopback-only host port `127.0.0.1:8080 -> 8080`.
- Docker health is `healthy`; current resource sample was about 20.7 MiB / 956.4 MiB (2.16%), 1.15% CPU, 7 PIDs. No zombie processes were present in the container process list.
- The persistent `kings-data` volume is mounted read/write at `/data`; the SQLite integrity check returned `ok`.
- The previous zombie accumulation was addressed by deploying with Docker's init reaper. Current runtime has no zombies and no restart count observed for this container.
- No KINGS-specific systemd service or timer was found; Docker is the service supervisor. A stopped rollback container remains present, but it is not running.
- Current 24-hour Docker logs contained no matching `error`, `exception`, `traceback`, `timeout`, `failed`, OOM, or killed markers. This does not erase the 17 persisted failed notification rows or historical incidents.

## 4. Ledger/database locations and schemas

**Verified:** application path is `/data/kings.sqlite3`; the host-backed file is in Docker volume `kings-data` under Docker's volume data directory. The file is approximately 1.07 MiB, mode `0644` as observed, and SQLite `integrity_check=ok` with journal mode `delete`.

| Table | Schema purpose and key columns |
|---|---|
| `signals` | Signal identity, symbol/side/method, status, JSON payload, lifecycle, revision/generation, source-candle timestamps, canonical/supersession links. |
| `signal_events` | Append-only-ish signal lifecycle/history: signal/opportunity identifiers, generation/revision, event type, candle close, timestamp, snapshot JSON, notes. |
| `market_touch_events` | Observed price touches: owner, generation, event type, price, timestamp. |
| `trades` | User-confirmed trade ledger: symbol/side, entry/quantity/stop/targets, best favourable price, status, source signal, remaining quantity, realized P&L, outcome, engine, closure, source snapshot, idempotency key. |
| `trade_events` | User-confirmed trade lifecycle/partial events with price, quantity, notes, timestamp, and idempotency key. |
| `notification_deliveries` | Persistent alert dedupe and delivery state: dedupe key, status, created/sent times. |
| `telegram_message_retention` | Telegram message/chat identifiers, category/group, send/delete deadlines, deletion status, attempts. |
| `telegram_updates` | Processed Telegram update IDs and timestamps. |
| `scan_runs` | Scan start/finish, status, and summary JSON/text. |
| `opportunity_outcome_archive` | Month/symbol/side/method/engine/lifecycle aggregates and archive timestamp. Currently empty. |

No credentials, tokens, private URLs, account identifiers, or sensitive account data are included in this report.

## 5. Monitoring, logs, schedulers, and current deployment

**Implemented / Verified:**

- FastAPI endpoints: `/live`, `/ready`, `/health`, authenticated admin scan/signals/trades/performance/dashboard routes, and a Telegram webhook route.
- The manager runs the hourly scan loop, signal lifecycle/price observation, hourly review, and edge-review notification. Telegram defaults to polling unless explicitly configured for webhook mode.
- Docker `HEALTHCHECK` uses readiness; the container uses the persistent volume and Docker init reaper.
- Runtime logs are available through Docker logs. Current scan summaries are persisted in `scan_runs`.
- Current production image is **Deployed** as `kings:v1.2.1-edge-independent-18d24ee`; the rollback image is stopped. The production environment file was observed at `/opt/kings/app/kings_finish/.env` with owner `root:root` and mode `600`. It was not read or modified.

No KINGS systemd unit/timer was found; `docker.service` is enabled. There was no deployment, restart, or configuration mutation during this audit.

## 6. Existing tests and latest evidence

**Tested (recorded prior evidence, not rerun during this read-only audit):**

- Full Python 3.12 Docker suite: **225 passed**, one summarized Starlette/httpx deprecation warning.
- `compileall`: passed.
- Targeted edge/manager tests: 8 passed.
- CI checks for the edge-isolation change: passed before merge.
- Synthetic edge benchmark: 10,000 fabricated trades, 0.407 seconds, maximum RSS about 55.9 MB.

The checkout contains tests for API, streams, consensus, engines, lifecycle, market data, providers, retention, Telegram, trade integrity/performance, and edge analytics. Older README/release notes contain smaller historical test totals; the 225-test run is the latest supplied evidence.

## 7. Does an Edge Refiner already exist?

**Verified: no dedicated Edge Refiner class/module exists.**

**Implemented and Deployed primitives do exist:**

- `Store.edge_report()` in `kings/storage.py` reads confirmed closed trades only, ranks candidate cohorts, retains losses as guardrails, computes gross R metrics/drawdown, and flags a simple recent-decay condition.
- Telegram/UI rendering exposes edge review and monthly report text.
- `KingsManager._notify_edge_reviews()` sends review-only notices after scans. The current implementation wraps that work in a five-second timeout and marks it `FAILED`/`TIMEOUT` without failing the signal scan.
- The code does not mutate strategy rules, risk limits, candidate arbitration, or exchange execution from edge analytics.

**Live edge result:** `INSUFFICIENT_DATA`, 0 closed confirmed trades, 0 candidate patterns, 0 decay reviews, and `net_metrics_available=false`. Therefore no edge claim is currently supported.

## 8. Smallest safe integration point for a dedicated observation-only Edge Refiner

**Recommended (not implemented):** add a dedicated `kings/edge_refiner.py` module/class that consumes immutable confirmed-trade records, signal snapshots, lifecycle summaries, provider/scan metadata, and cost fields through read-only store methods. Invoke it after a completed scan or as an isolated scheduled task, outside candidate generation, arbitration, risk checks, and all order paths.

The refiner should emit only reports/observations (candidate patterns, sample sizes, expectancy, drawdown, regime/provider context, and decay warnings) to a separate report sink or read-only notification. If persistence is required, use a separate append-only report table rather than mutating `signals`, strategy parameters, or trades. Its failure must be bounded and must never block signal generation, as the existing edge-review timeout already demonstrates.

## 9. Missing evidence, blockers, and risks

1. **No confirmed fills or exits:** edge analytics cannot establish profitability, long/short outcomes, TP/SL/BE behavior, expectancy, or drawdown.
2. **17 failed notification deliveries:** delivery is not fully verified; investigate their causes before relying on Telegram as the sole alert channel.
3. **Three partial scans:** the summaries need classification (provider degradation, timing, or application defect); no complete historical missed-scan dataset exists.
4. **No net-cost accounting:** fees, funding, slippage, and other costs are absent, so current metrics are gross-only.
5. **No measured false-positive/late-entry/near-miss labels:** lifecycle events are useful evidence but do not quantify those categories.
6. **Provider consensus can be neutral or unavailable:** provider preflight currently passes, but neutral funding or insufficient directional evidence legitimately yields no directional consensus; this is not proof of a provider outage.
7. **Dirty working tree and untracked artifacts:** release provenance is ambiguous until reconciled. Do not commit or deploy the checkout wholesale.
8. **Database file permissions:** the observed SQLite file mode is `0644`; review whether least-privilege storage permissions are appropriate for the deployment without changing them during this audit.
9. **Documentation drift:** some release notes describe older test counts or older verification status. Reconcile documentation with current runtime evidence before the next release.
10. **Edge Refiner is not yet a component:** existing analytics are a safe read-only primitive, not the requested independent refiner. Any future implementation should preserve the isolation boundary above.

## 10. Audit conclusion

**Verified Live:** KINGS is running in observation/manual-execution mode, the container is healthy, both approved symbols have fresh order-book/stream data, and the persistent database is structurally sound.  
**Tested:** the latest supplied Python 3.12 suite passed 225 tests.  
**Not Verified:** a profitable trading edge, complete alert delivery, complete missed-opportunity accounting, net performance, or a dedicated Edge Refiner.  
**Recommended next safe step:** resolve the notification failures and partial-scan evidence, begin recording user-confirmed fills/exits and costs, then implement an isolated observation-only Edge Refiner only after those evidence paths are reliable. No strategy or deployment change is justified by the current zero-trade sample.
