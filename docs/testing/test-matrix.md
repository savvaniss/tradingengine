# Test Matrix

## Runtime and API

| Capability | Test Type | Coverage Status |
|---|---|---|
| Control-plane health and strategy controls | Integration | Implemented |
| Telemetry history and analytics endpoints | Integration | Implemented |
| Recorded backtest synchronous endpoint | Integration | Implemented |
| Async backtest submit/status/list | Integration | Implemented |
| Async cancel/export/metrics/cancel-all | Integration | Implemented |
| Backtest job persistence and retention | Unit | Implemented |

## Replay and Determinism

| Capability | Test Type | Coverage Status |
|---|---|---|
| Replay deterministic result hash | Replay | Implemented |
| Canonical event ordering behavior | Replay | Implemented |
| Recorded-data range replay | Replay | Implemented |
| Backtest input validation | Unit | Implemented |

## Recorder and Operations

| Capability | Test Type | Coverage Status |
|---|---|---|
| Recorder health and stale detection | Unit | Implemented |
| Recorder cursor persistence/resume | Unit | Implemented |
| Retention pruning and compaction | Unit | Implemented |
| Worker monitor/health endpoints | Unit/Integration | Implemented |

## Remaining Gaps (Next Iterations)

1. End-to-end sandbox order lifecycle across exchange testnet in CI.
2. Sustained-load queue depth and throughput benchmarks for backtest workers.
3. Chaos scenarios for control-plane restart during heavy async backtest load.
4. Frontend smoke tests for operator controls and backtest workflow.
