# Contracts

This folder contains versioned, machine-readable contracts used across services.

## Layout

- `events`: Event schemas exchanged on the event bus.
- `replay`: Replay session and dataset contracts.
- `api`: Synchronous API contracts.

## Current Coverage

- Control-plane OpenAPI (`api/control-plane.openapi.yaml`) includes strategy controls, telemetry, synchronous recorded backtest endpoint, and asynchronous recorded backtest job APIs.
- Async job APIs include status polling, single-job export, list export, queue metrics, single-job cancel, and bulk cancel.
- Event schemas include lifecycle contracts for market, strategy, risk, execution, control-plane state changes, and recorded-backtest job lifecycle progress updates.

## Compatibility Rules

1. Contract filenames include semantic version tags.
2. Breaking changes require a new versioned file.
3. CI contract tests must pass before merge.
