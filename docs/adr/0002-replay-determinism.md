# ADR 0002: Replay Determinism Requirement

## Status
Accepted

## Context
Backtesting trust depends on reproducible behavior across runs.

## Decision
All replay runs must be deterministic under fixed dataset and configuration.

## Consequences
- Requires strict clock control and seed management.
- Disallows uncontrolled external calls during replay.
