# Deployment Blueprint

## Scope

This blueprint defines deployment and scaling behavior for the control plane, replay/backtest workloads, and supporting state stores across local and AKS environments.

## Environment Strategy

1. Local and early integration
- Docker Compose for fast iteration.
- Single-host services: control plane, runtime services, frontend, state stores.

2. Cloud target
- AKS with namespace-per-environment (`dev`, `stage`, `prod`).
- Dedicated node pools for latency-sensitive workloads.
- Replay and backtest pods isolated from live trading pods.

## Workload Partitioning

1. Control Plane
- Stateless API deployment.
- Scales by request rate and polling concurrency.

2. Async Backtest Workers
- Decoupled deployment tier.
- Scales by queue depth and throughput SLO.

3. Recorder/Ingestion Workers
- Stateful cursor resume.
- Health and stale-ingestion metrics drive alerts.

4. Frontend
- Static site served independently.
- Polling interval tuned to avoid control-plane overload.

## Scaling Policy

Primary autoscaling inputs:
1. Backtest queue depth (`GET /backtests/recorded/jobs/metrics`).
2. API p95 latency (`/health`, `/telemetry`, job status polling).
3. CPU and memory saturation.
4. Recorder staleness and ingestion lag.

Recommended policy baseline:
- Scale out backtest workers when queue depth exceeds threshold for sustained window.
- Scale in only after queue depth and utilization remain below lower threshold.
- Keep one warm replica for control plane in non-local environments.

## Availability and Rollouts

1. Release strategy
- Stage from `develop`.
- Promote to production from protected `main`.
- Canary or blue/green rollout for control plane and execution-adjacent components.

2. Rollback triggers
- Health endpoint failures.
- SLO burn-rate alerts.
- Elevated failed job ratio.
- Stale telemetry beyond freshness SLO.

3. Rollback actions
- Revert deployment to last healthy image/tag.
- Preserve persistent job/telemetry stores for forensic analysis.

## State and Persistence

1. Job and telemetry history
- Persist to durable volume or managed store.
- Required for restart continuity and audit exports.

2. Recorder state
- Cursor files or equivalent durable checkpointing.
- Protect against duplicate ingestion on restart.

3. Retention controls
- Backtest and recorder history bounded by age/count policy.
- Compaction runs during low-load windows.

## Security and Access

1. Secrets
- Store credentials in Key Vault (AKS) or local secret injection for compose.
- No secrets in image layers or repository.

2. Network
- Restrict control plane to operator and trusted internal networks.
- Separate data-plane from control-plane traffic paths.

3. Audit
- Export endpoints and lifecycle logs retained for incident analysis.

## SLO Alignment

Deployment gates should enforce:
1. Control plane availability SLO.
2. Backtest completion reliability.
3. Telemetry freshness.
4. Recorder ingestion continuity.

## AKS Readiness Checklist

1. Namespace and RBAC separation completed.
2. HPA/KEDA policies linked to queue depth and latency metrics.
3. Pod disruption budgets for control and execution-critical services.
4. Liveness/readiness probes validated for control plane and workers.
5. Log/metric export wired to central observability sink.
6. Rollback tested in stage with synthetic failure.
