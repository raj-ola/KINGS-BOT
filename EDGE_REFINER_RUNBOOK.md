# KINGS Edge Refiner runbook

The Edge Engine is an independent, observation-only service. It may run as a
separate container beside KINGS, but it must never be imported into KINGS
strategy, execution, or manager code.

For a one-shot local pass:

```bash
python scripts/run_edge_refiner.py \
  --peir-export /peir-export/edge-performance.jsonl \
  --evidence-db /data/edge-refiner/evidence.sqlite3 \
  --report-dir /data/edge-refiner/reports \
  --stale-after-seconds 90
```

For the recurring service, use the Edge image with a read-only PEIR export
mount and a separate writable edge-data volume. The recurring worker does not
read the KINGS SQLite database. The default interval is five minutes; the
worker is single-flight and never queues overlapping passes.

Build the dedicated image locally; this Dockerfile copies only the Edge
runtime modules and does not change the KINGS bot image:

```bash
docker build -f Dockerfile.edge -t kings-edge:local .
```

Run the preflight as the same container user and stop on `FAIL`:

```bash
python scripts/edge_preflight.py \
  --peir-export /peir-export/edge-performance.jsonl \
  --evidence-db /edge-data/evidence.sqlite3 \
  --report-dir /edge-data/reports
```

Preflight verifies that the approved PEIR export exists, uses `.json` or
`.jsonl`, stays within the bounded input size, and is readable. It also checks
that the export and evidence paths are separate and that the edge-data output
is writable. It does not modify PEIR or KINGS state.

The recurring operating mode is fixed at five minutes (`300` seconds),
single-flight, KINGS-only, and local Docker only. The export volume must
already contain an owner-approved PEIR JSON/JSONL export; a missing or empty
export keeps the service degraded and never creates synthetic evidence.
Local evidence, reports, audit rows, and run history use a bounded 30-day
retention policy.

```bash
docker volume create kings-edge-data
docker volume create kings-edge-export
docker run -d --init --name kings-edge --restart unless-stopped \
  --env KINGS_EDGE_API_TOKEN=<protected-token> \
  --env KINGS_EDGE_PEIR_EXPORT=/peir-export/edge-performance.jsonl \
  --env KINGS_EDGE_EVIDENCE_DB=/edge-data/evidence.sqlite3 \
  --env KINGS_EDGE_REPORT_DIR=/edge-data/reports \
  --env KINGS_EDGE_INTERVAL_SECONDS=300 \
  --env KINGS_EDGE_RUN_RETENTION_DAYS=30 \
  --mount source=kings-edge-export,target=/peir-export,readonly \
  --mount source=kings-edge-data,target=/edge-data \
  --health-cmd='python -c "import urllib.request; urllib.request.urlopen(\"http://127.0.0.1:8081/ready\", timeout=4)"' \
  --health-interval=30s --health-timeout=5s --health-retries=3 \
  --publish 127.0.0.1:8081:8081 \
  kings-edge:local \
  uvicorn kings.edge_service:app --host 0.0.0.0 --port 8081
```

After launch, verify all three states, in order:

```bash
curl -fsS http://127.0.0.1:8081/live
curl -fsS -H "Authorization: Bearer $KINGS_EDGE_API_TOKEN" http://127.0.0.1:8081/ready
curl -fsS -H "Authorization: Bearer $KINGS_EDGE_API_TOKEN" http://127.0.0.1:8081/report
```

`/ready` must be HTTP 200 only after a successful pass. A container that is
running but has no successful pass is not healthy.

The edge container must not receive exchange credentials, Telegram tokens, or
write access to PEIR, KINGS data, or the export volume. `/live` is a
non-sensitive liveness endpoint. `/ready`, `/health`, and `/report` are
read-only authenticated service endpoints; bind them to loopback or an
authenticated internal network. The service has no PEIR write
client, order client, strategy/configuration writer, or automatic
recommendation path.

The default provider freshness threshold is 90 seconds. It can also be kept in
`config.example.json` or overridden with `--stale-after-seconds`. Provider
observations beyond the threshold, failed provider status, and incomplete
inputs force affected grouped evidence to `INSUFFICIENT_EVIDENCE`.

The PEIR export is opened read-only. The evidence database and report
directory are separate from KINGS state. Review the JSON and Markdown outputs,
then review the append-only `audit_log` and `proposals` tables. A proposal must
remain `PENDING_HUMAN` until an explicitly authorized human review. No proposal
automatically edits live, paper, staging, strategy, risk, credentials, or
deployment state.

Interpretation rules: LONG and SHORT are separate; NEARUSDT and AAVEUSDT are
the only accepted symbols; observed touches are not fills; paper results are
labeled when present; missing source evidence is unavailable; insufficient
sample is not a weakness; no report claims profitability from a small sample.

Operational checks are limited to inspecting generated files and SQLite rows.
Do not place, modify, or cancel exchange orders. Deployment or restart requires
the target host to be identified and the resulting container health and latest
successful run to be verified.
