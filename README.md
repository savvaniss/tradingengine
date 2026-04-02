# Trading Engine

High-performance multi-exchange crypto trading platform with:
- Concurrent multi-strategy trading
- Real-time operator terminal
- Deterministic backtesting and session replay
- AKS-ready infrastructure using Terraform and Azure Verified Modules (AVM)

## Implementation Status

This repository is initialized with the production-oriented skeleton:
- Monorepo layout for services, frontend, infrastructure, and tests
- Docker Compose baseline for local development
- CI quality gates (lint, test, terraform checks)
- Terraform environment layout (`dev`, `stage`, `prod`)
- Bootstrap automation entrypoint for Azure prerequisites
- Full architecture documentation, contracts, ADRs, and runbooks

## Monorepo Structure

- `services/market-data-rs`: Rust market data pipeline service
- `services/execution-rs`: Rust execution/risk gateway service
- `services/strategy-py`: Python strategy orchestration and research runtime
- `apps/frontend`: Operator terminal frontend
- `infra/terraform`: Terraform AVM-based infrastructure stacks
- `scripts/bootstrap`: One-command bootstrap automation for prerequisites
- `tests`: Unit, integration, and replay-focused test suites
- `docs`: Architecture decisions and governance docs

## Quick Start

1. Validate local tooling:
   - Docker and Docker Compose
   - Rust toolchain
   - Python 3.12+
   - Node.js 20+
   - Terraform 1.7+

2. Run local stack:

```bash
docker compose up --build
```

3. Run core checks:

```bash
make check
```

4. Generate local Terraform plans for all environments:

```bash
make terraform-plan
```

5. Run Terraform lint and security scans:

```bash
make terraform-lint
make terraform-security
```

6. Run Terraform drift checks:

```bash
make terraform-drift
```

7. Run infrastructure bootstrap (dry run):

```bash
./scripts/bootstrap/bootstrap.sh --subscription-id <subscription-id> --dry-run
```

## Architecture Artifacts

- `docs/architecture`: end-to-end architecture design
- `contracts`: versioned event/replay/API contracts
- `docs/testing/test-strategy.md`: quality and validation strategy
- `docs/runbooks`: operational incident playbooks
- `docs/adr`: architecture decision records

## Terraform Environment Inputs

- `infra/terraform/environments/dev/dev.auto.tfvars`
- `infra/terraform/environments/stage/stage.auto.tfvars`
- `infra/terraform/environments/prod/prod.auto.tfvars`

Use stage for AKS version pin rehearsal, then promote the same `kubernetes_version` to prod.

## Implemented Runtime Slice

- Deterministic replay engine: `services/strategy-py/strategy_engine/replay.py`
- Backtesting wrapper over replay core: `services/strategy-py/strategy_engine/backtesting.py`
- Pre-trade risk evaluator: `services/strategy-py/strategy_engine/risk.py`
- Execution pipeline with risk gate and lifecycle reconciliation: `services/strategy-py/strategy_engine/execution_pipeline.py`
- Execution runtime orchestration loop (submit, track, reconcile): `services/strategy-py/strategy_engine/execution_runtime.py`
- Control-plane HTTP endpoints (`/health`, strategy pause/resume, emergency stop): `services/strategy-py/strategy_engine/control_plane.py`
- Strategy supervisor with signal generation and pause/emergency enforcement: `services/strategy-py/strategy_engine/strategy_supervisor.py`
- Market feed bridge from topic stream to strategy loop: `services/strategy-py/strategy_engine/market_feed.py`
- Exchange adapter interface and simulator: `services/strategy-py/strategy_engine/exchange.py`
- Binance testnet adapter with signed submit/cancel/status and clock-drift guard: `services/strategy-py/strategy_engine/exchanges_binance.py`
- Contract validator: `scripts/validate_contracts.py`
- Runtime schema validator: `services/strategy-py/strategy_engine/schema_runtime.py`
- Event bus and event store: `services/strategy-py/strategy_engine/event_bus.py`, `services/strategy-py/strategy_engine/event_store.py`
- File-based topic stream bus: `services/strategy-py/strategy_engine/event_stream.py`
- Open-order reconciliation worker for lifecycle transitions: `services/strategy-py/strategy_engine/reconciliation_worker.py`
- Long-running reconciliation loop and worker CLI: `services/strategy-py/strategy_engine/reconciliation_loop.py`, `services/strategy-py/strategy_engine/worker.py`
- Worker state persistence and monitoring endpoints: `services/strategy-py/strategy_engine/worker_state.py`, `services/strategy-py/strategy_engine/worker_monitor.py`

Run contract checks locally:

```bash
python scripts/validate_contracts.py
```

Run example replay session:

```bash
make replay-example
```

Run replay -> risk gate -> execution integration (with event store assertions):

```bash
make replay-with-events
```

Run control-plane server:

```bash
python -m strategy_engine --mode control-plane \
   --host 127.0.0.1 --port 8081 \
   --state-file runtime/control-plane/state.json \
   --event-log runtime/control-plane/events.ndjson \
   --contracts-root /Users/savvaniss/dev/personal/tradingengine \
   --stream-root runtime/streams --market-topic market-events
```

Enable automatic signal-to-execution chaining in the same runtime:

```bash
python -m strategy_engine --mode control-plane \
   --execution-enabled \
   --execution-order-quantity 0.01 \
   --execution-max-notional 1000 \
   --telemetry-initial-cash 100000
```

Control-plane runtime runs a background strategy supervisor loop by default, consuming market events from `runtime/streams/market-events.ndjson`.
Disable it for API-only mode with:

```bash
python -m strategy_engine --mode control-plane --no-strategy-loop
```

The operator frontend polls control-plane APIs at `http://127.0.0.1:8081` by default and supports:
- live health status
- pause/resume by strategy id
- emergency-stop trigger
- paused strategy list and activity log
- market history charts for BTCUSDT and ETHUSDT
- portfolio cash/equity metrics with live equity curve

Telemetry endpoint exposed by control-plane runtime:

- `GET /telemetry`: market snapshots, signal counters, execution counters, and portfolio/equity history

Run reconciliation worker once (single cycle):

```bash
make worker-once
```

Run continuous reconciliation worker:

```bash
make worker-loop
```

Worker HTTP endpoints:

- `GET /health`: worker status and tracked order count
- `GET /metrics`: Prometheus-compatible counters and gauges

Run with Binance testnet adapter in dry-run mode:

```bash
python -m strategy_engine.worker \
   --adapter binance-testnet \
   --contracts-root /Users/savvaniss/dev/personal/tradingengine \
   --binance-api-key "$BINANCE_API_KEY" \
   --binance-api-secret "$BINANCE_API_SECRET" \
   --seed-symbol BTCUSDT --seed-side BUY --seed-quantity 0.01 --seed-price 100
```

Run with Binance live testnet calls:

```bash
python -m strategy_engine.worker \
   --adapter binance-testnet --binance-live \
   --contracts-root /Users/savvaniss/dev/personal/tradingengine \
   --binance-api-key "$BINANCE_API_KEY" \
   --binance-api-secret "$BINANCE_API_SECRET"
```

Run worker in Docker Compose profile:

```bash
docker compose --profile workers up --build reconciliation-worker
```

## Branching Strategy (Summary)

- `main`: production, protected
- `develop`: integration/staging
- `feature/*`: short-lived implementation branches
- `release/*`: stabilization
- `hotfix/*`: urgent production fixes from `main`

Detailed governance is in `docs/branching-strategy.md`.
