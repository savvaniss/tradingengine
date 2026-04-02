# Test Strategy

## Pyramid

1. Unit tests: deterministic logic, risk calculations, schema validators.
2. Contract tests: event schemas and API compatibility.
3. Integration tests: service interactions and state transitions.
4. Replay tests: deterministic backtesting and drift checks.
5. End-to-end tests: exchange sandbox workflow and operator controls.
6. Chaos tests: exchange outage and latency degradation.

## Mandatory Gates

- No merge on failed contract tests.
- No merge on failed replay determinism tests.
- No release on failed risk/compliance regression tests.

## Replay-Specific Tests

- Same dataset + config yields equal result hash.
- Out-of-order event dataset produces same sorted replay behavior.
- Simulated partial fills and slippage are deterministic under fixed seed.

## Performance Tests

- Event throughput tests.
- Strategy fan-out tests.
- Latency budget tests for signal-to-submit path.
