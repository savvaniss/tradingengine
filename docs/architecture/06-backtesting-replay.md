# Backtesting and Replay Architecture

## Input Sources

1. Historical market datasets.
2. Recorded session datasets captured from live operations.

## Replay Pipeline

1. Session manifest load.
2. Event stream validation and checksum verification.
3. Deterministic clock initialization.
4. Market event playback.
5. Strategy runtime execution.
6. Execution simulation (fee, slippage, latency, partial fills).
7. Metrics aggregation and artifact publishing.

## Determinism Rules

- Fixed random seeds per run.
- Deterministic event ordering by canonical sort key.
- Explicit clock mode (`realtime`, `accelerated`, `step`).
- External network calls disabled in replay.

## Output Metrics

- PnL and drawdown.
- Hit ratio and expectancy.
- Execution quality and slippage attribution.
- Risk violations and compliance anomalies.

## Validation

- Replay determinism test: same dataset + config -> identical result hash.
- Drift analysis: backtest vs live performance deltas by strategy and regime.
