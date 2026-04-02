# Deployment Topology

## Early Environments

Use Docker Compose for local and early integration:
- strategy runtime
- market data service
- execution service
- frontend
- postgres
- redis

## Target Production

AKS-based deployment with Helm/Kustomize overlays:
- Separate namespaces per environment.
- Dedicated node pools for latency-sensitive services.
- Horizontal scaling for strategy workers and adapters.
- Pod disruption budgets for core control-plane services.

## Release Strategy

- Staging deployment from `develop`.
- Canary or blue/green production rollout from `main`.
- Automated rollback on health and SLO breach.

## Runtime Separation

- Data plane services isolated from control plane services.
- Replay workloads isolated from live trading workloads.
- Compliance/audit path isolated from high-frequency processing path.
