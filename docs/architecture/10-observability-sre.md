# Observability and SRE

## Telemetry Pillars

1. Metrics: latency, error rates, throughput, queue depth, risk breaches.
2. Logs: structured JSON with trace context.
3. Traces: request and event flow across services.

## Control-Plane Telemetry Surface

The strategy runtime exposes operator telemetry at `GET /telemetry`.

Primary fields:

- `market_latest`: latest known price per symbol.
- `market_history`: bounded per-symbol timeseries used by the operator charts.
- `signal_count`: total generated strategy signals since process start.
- `execution`: accepted/blocked execution counters.
- `portfolio`: mark-to-market portfolio snapshot (`cash`, `equity`, `positions`).
- `equity_history`: bounded equity curve for live operator monitoring.

Telemetry collection characteristics:

- In-process, thread-safe aggregation.
- Bounded history windows to cap memory.
- No external telemetry dependency required for local control-plane operation.

## Runtime Health Model

- `GET /health`: liveness and emergency-stop state.
- `GET /strategies`: paused/active strategy supervisory state.
- `GET /telemetry`: market, execution, and portfolio runtime state.

These three endpoints are the minimum operator observability contract for local and non-production deployments.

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
- On-call rotations and escalation policy.
- Postmortem template with action tracking.

## Operational Dashboards (Minimum)

- Strategy supervision dashboard: pause/resume counts and emergency-stop state.
- Execution gate dashboard: attempts, accepted, blocked, and reason distribution.
- Portfolio dashboard: live equity curve, cash, and symbol position inventory.
