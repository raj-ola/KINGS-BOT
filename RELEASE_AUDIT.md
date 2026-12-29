# KINGS V1.2 integration release audit

## Verified in this working copy
- Symbol allowlist remains NEARUSDT and AAVEUSDT only.
- Bybit V5 linear integration is public market-data only; no exchange order-placement, amendment or cancellation code is present.
- The clean integration copy uses Bybit REST ticker/kline/order-book endpoints and Bybit public linear WebSocket order-book/ticker topics. The existing KINGS strategy and manual-execution boundary are unchanged.
- A separate read-only Bybit Demo account preflight now validates authenticated API-key metadata and wallet-balance reachability without attaching credentials to the KINGS scan or execution path.
- 4H completed candles remain the setup timeframe. Independent long/short screening retains first-touch demand/supply, breakout/breakdown retest, countertrend sweep/reclaim and sweep/rejection, and initial EMA20 reversal candidates.
- Completed 1H, 1D, 3D, 1W and 1M context is collected when available. A separate daily swing generator now creates multi-day demand/supply pullback candidates from completed 1D pivots, daily ATR, structural stops and staged targets. Swing candidates are ranked by the General Manager with higher-timeframe context; this is rule-based and not statistically calibrated.
- General Manager ranks candidates and retains opposing sides for manual review. Scores are heuristic ranking points, not calibrated win probabilities.
- BingX public premium-index and open-interest calls are optional. Funding context accepts the documented `time`/`updateTime` source timestamp, validates symbol and freshness, and contributes a bounded adjustment only. Open interest is independently checked for symbol, positive value and fresh `time`.
- Blockmetric coin-filtered 24h liquidation summaries are optional. The documented `data.longUsd`, `data.shortUsd`, and `data.updatedAt` fields are validated; the ranking adjustment is bounded and only corroborative. Keyless access is disabled by default because of its restricted quota/licence.
- Bybit mark-price events are forwarded from the stream consumer to a live price observer. Signal entry-zone and structural-invalidation touches, plus registered open-trade stop/target touches, are persisted and deduplicated. An unfilled signal does not generate TP/SL trade-outcome alerts. Monitor health exposes event count, last event timestamp, source-to-receipt delay and notification failures.
- `/live`, `/ready` and `/health` endpoints distinguish process liveness from recent-scan readiness.
- Optional provider failures are isolated from the core technical scan.
- Cross-provider consensus uses two distinct domains: BingX funding crowding and Blockmetric liquidation imbalance. Each contributes at most one vote; open interest is participation context only. Stale, invalid, neutral and unavailable evidence is excluded. Disagreement is surfaced; the bounded +/-3.2-point adjustment is advisory and cannot veto or create a technical candidate.

- Social/news-provider integration and associated scoring are removed from this development release. Advisory consensus is limited to BingX funding and Blockmetric liquidation evidence.
## Test evidence — final independent recheck and corrections
- Original V1.2 archive integrity (`ZipFile.testzip`): passed.
- Original V1.2 source baseline: `python -m compileall -q kings tests` passed; `python -m pytest -q -p no:cacheprovider`: **151 passed**.
- Deeper integration review found and corrected two issues not covered by the original suite: (1) same-side candidates could inherit the last candidate's provider consensus; (2) General Manager converted fractional consensus adjustments to integers.
- Consensus now travels with each exact candidate into General Manager arbitration; fractional adjustments are preserved. Invalid boolean and non-finite adjustments are excluded.
- Readiness now returns HTTP 503 until both allowed symbols complete a recent successful scan, rather than returning HTTP 200 with `ready: false`. Docker healthcheck and optional Railway healthcheck configuration now target `/ready`.
- Added Oracle VM Docker deployment guidance, persistent-volume safeguards and localhost-only default port binding.
- Final `python -m compileall -q kings tests scripts`: passed.
- Final `python -m pytest -q -p no:cacheprovider`: **166 passed**.
- Final ZIP archive integrity: passed; see final release checksum in the handoff.
- Tests ran under Python 3.13.5. Docker is not installed in this audit environment, so an actual Docker image build against the Dockerfile's Python 3.12 base remains to be verified on Oracle.

## Not complete / not verified
- Hammer adapter is not implemented: no deployed Hammer endpoint, authentication scheme or production payload contract has been supplied. The existing versioned contract is only a future integration boundary.
- Independent swing candidate generation is implemented and unit-tested; forward/out-of-sample performance calibration remains outstanding.
- No live Bybit stream or Demo account connection has been verified from this Windows host. The read-only Bybit public and Demo account preflights were attempted but failed with outbound `ConnectError`; this is not a provider pass.
- Price-touch monitor unit tests pass, including reconnect, queue-overflow, event deduplication, non-fill semantics and observed event-delay tracking. Live feed continuity, Telegram delivery and end-to-end alert latency remain to be verified on Oracle.
- Oracle server address, SSH/console access, OS, deployment directory and persistent volume mount are not available in this session. Therefore no deployment has been performed.
- `scripts/provider_preflight.py` is included for live read-only validation on the deployment host once server-side provider credentials and feature flags are configured.
- The user's local Windows repository, active processes, runtime databases and GitHub branch have not been modified by this release build.

## Deployment gate
Do not call this production-live until the Oracle host is identified, `/data` is backed by persistent storage, secrets are configured on the server, `/ready` becomes true after the first completed scan, and read-only market streams plus Telegram alerts are smoke-tested. Keep `KINGS_MODE=observe`; KINGS remains manual-execution only.


## Applied arbitration correction — 12 Dec 2026
- Kept the 4H trend-following, countertrend-recovery and trend-reversal engines independent.
- Restricted the Swing manager to independently generated `SWING_*` candidates from completed daily structure. Higher-timeframe alignment no longer relabels a 4H candidate as a Swing candidate.
- Added regression coverage proving that a 4H setup remains a 4H setup when all higher timeframes align, and that an independently generated daily Swing candidate is not automatically vetoed by opposing higher-timeframe bias.
- Validation after this correction: `python -m compileall -q kings tests` passed; `python -m pytest -q -p no:cacheprovider` passed with 144 tests.


## V1.2 cross-provider consensus addition — 12 Dec 2026
- Added `kings.consensus.evaluate_cross_provider_consensus` with one vote per independent intelligence domain, bounded confidence adjustment, source coverage and disagreement reporting.
- Integrated consensus into candidate ranking, General Manager arbitration metadata and signal notifications.
- Consensus is advisory-only: it cannot generate or veto a technical candidate. A single source is LIMITED; stale/unavailable/neutral inputs are excluded.
- Added regression tests for unanimous support, limited single-source evidence, conflicting evidence, stale/unavailable source exclusion, no-evidence neutrality and invalid side handling.
- Full validation: `python -m compileall -q kings tests` passed; `python -m pytest -q -p no:cacheprovider` passed with 151 tests.


## Final double-check corrections — 12 Dec 2026
- Candidate-specific consensus context now remains attached to each candidate through arbitration; same-side candidates no longer overwrite one another's provider evidence.
- General Manager preserves fractional ranking adjustments rather than truncating them.
- Consensus rejects boolean, NaN and infinite adjustment values.
- `/ready` and `/health` now return HTTP 503 until both allowed symbols complete a successful scan; a partial scan is not marked ready. Container/orchestrator health checks target `/ready`.
- The live preflight now checks Bybit public REST price and completed 4H candles for both symbols, each enabled optional provider, and can send a Telegram test only when `--telegram-test` is explicitly supplied.
- Telegram notification success now requires the Telegram API response field `ok: true`; HTTP errors, malformed responses and API-level rejection return failure without exposing credentials in logs.
- Blockmetric liquidation totals, BingX open interest and consensus adjustments reject non-finite values.
- Oracle VM deployment notes document persistent volume reuse, environment-file permissions, localhost binding, readiness verification and live preflight commands.
- Revalidated the complete suite with warnings treated as errors: 166 passed.
