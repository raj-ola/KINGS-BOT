# KINGS Edge Refiner gap report

Inspection date: 2026-12-19. No AGENTS.md was present in or above this
workspace. Existing uncommitted files were preserved.

The existing KINGS boundary is Binance public market data for NEARUSDT and
AAVEUSDT, completed-candle strategy analysis, SQLite lifecycle storage, and
manual execution. Orders are never placed, modified, or cancelled.

Existing evidence available for read-only collection:

- `signals` and `signal_events`: generated/qualified candidates, geometry,
  direction, lifecycle, revisions, invalidation and expiry.
- `trades` and `trade_events`: user-confirmed manual fills and outcomes;
  price touches are not fills.
- `scan_runs`: scan status, errors, symbol summaries, provider status and
  notification failure counts.
- `notification_deliveries` and market-touch records: deduplication and alert
  observations.

Gaps in the source schema are not guessed: rejected candidates, explicit missed
opportunities, near-misses, per-provider request latency/freshness, and a
first-class paper/simulation flag are only available when supplied by a source
record. The refiner marks missing coverage as unavailable.

The implementation therefore uses a separate, versioned SQLite evidence store,
an append-only audit log, one-shot read-only ingestion, and JSON/Markdown
reports. It does not import or call the strategy, manager, execution, config,
deployment, credential, or notification mutation paths.
