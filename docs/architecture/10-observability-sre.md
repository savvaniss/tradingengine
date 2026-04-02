# Observability and SRE

## Telemetry Pillars

1. Metrics: latency, error rates, throughput, queue depth, risk breaches.
2. Logs: structured JSON with trace context.
3. Traces: request and event flow across services.

## Historical Market Data Retention

- Real market data can be captured from exchange public kline APIs into local NDJSON storage.
- Data is partitioned by symbol and UTC day to support month-scale datasets.
- Recorded datasets are replayable through the same deterministic backtesting runtime.
- Continuous recorder loop persists a cursor state file and resumes from last offset after restart.
- Recorder exposes `/health` and `/metrics` endpoints for ingestion observability.
- Stale-ingestion detection flags degraded health when no writes occur within threshold.
- Retention policy prunes old daily partitions by age (`retention-days`).
- Compaction policy deduplicates same-timestamp points in active day partitions.

## Control-Plane Telemetry Surface

The strategy runtime exposes operator telemetry at `GET /telemetry`.

Primary fields:

- `market_latest`: latest known price per symbol.
- `market_history`: bounded per-symbol timeseries used by the operator charts.
- `signal_count`: total generated strategy signals since process start.
- `execution`: accepted/blocked execution counters.
- `portfolio`: mark-to-market portfolio snapshot (`cash`, `equity`, `positions`).
- `equity_history`: bounded equity curve for live operator monitoring.
- `drawdown`: current and max drawdown percentages derived from equity history.
- `strategy_pnl`: per-strategy attributed PnL/equity snapshots.

Telemetry collection characteristics:

- In-process, thread-safe aggregation.
- Bounded history windows to cap memory.
- No external telemetry dependency required for local control-plane operation.
- Snapshot persistence to NDJSON for post-run replay and audit analytics.

## Runtime Health Model

- `GET /health`: liveness and emergency-stop state.
- `GET /strategies`: paused/active strategy supervisory state.
- `GET /telemetry`: market, execution, and portfolio runtime state.
- `GET /telemetry/history`: persisted telemetry snapshot history.
- `GET /telemetry/analytics`: replay analytics over persisted snapshots.
- `GET /backtests/recorded`: deterministic backtest over recorded market-data ranges.
- `POST /backtests/recorded/jobs` + `GET /backtests/recorded/jobs/<job_id>`: asynchronous recorded-data backtest execution for long windows.
- `GET /backtests/recorded/jobs`: recent job inventory for operator and audit visibility.
- `POST /backtests/recorded/jobs/<job_id>/cancel`: cancellation request path for queued/running jobs.
- `GET /backtests/recorded/jobs/<job_id>/export?format=json|csv`: completed-job export for reporting/audit.

Async backtest jobs are persisted to NDJSON history so status and outcomes survive control-plane restarts.
History retention is bounded by age and max-job settings at runtime startup.

These endpoints form the minimum operator observability contract for local and non-production deployments.

## SLO Set

- Trading intent to order submit latency.
- Order lifecycle completion success rate.
- Replay job completion reliability.
- Exchange connectivity availability.
- Control-plane telemetry freshness (last update age).
- Portfolio equity continuity (no stale gap in update window).

## Alerting

- SLO budget burn alerts.
- Exchange disconnect alerts.
- Reconciliation mismatch alerts.
- Latency outlier alerts.

## Incident Readiness

- Playbooks under `docs/runbooks`.
- Severity and escalation matrix in `docs/runbooks/incident-severity-escalation.md`.
- Go-live readiness checklist in `docs/runbooks/go-live-readiness-checklist.md`.
- Postmortem template with action tracking.

## Operational Dashboards (Minimum)

- Strategy supervision dashboard: pause/resume counts and emergency-stop state.
- Execution gate dashboard: attempts, accepted, blocked, and reason distribution.
- Portfolio dashboard: live equity curve, cash, and symbol position inventory.
- Strategy attribution dashboard: top/bottom strategy PnL and contribution drift.
- Replay analytics dashboard: selectable telemetry window with return and drawdown summaries.
- Replay trend dashboard: windowed equity chart rendered from persisted telemetry history.
