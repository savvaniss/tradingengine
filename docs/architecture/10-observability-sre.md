# Observability and SRE

## Telemetry Pillars

1. Metrics: latency, error rates, throughput, queue depth, risk breaches.
2. Logs: structured JSON with trace context.
3. Traces: request and event flow across services.

## SLO Set

- Trading intent to order submit latency.
- Order lifecycle completion success rate.
- Replay job completion reliability.
- Exchange connectivity availability.

## Alerting

- SLO budget burn alerts.
- Exchange disconnect alerts.
- Reconciliation mismatch alerts.
- Latency outlier alerts.

## Incident Readiness

- Playbooks under `docs/runbooks`.
- On-call rotations and escalation policy.
- Postmortem template with action tracking.
