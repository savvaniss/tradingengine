# Test Strategy

## Objectives

1. Keep live trading behavior safe under regressions.
2. Preserve deterministic replay/backtest outcomes.
3. Enforce contract compatibility between services and operator tooling.
4. Provide fast feedback for development and strict gates for release.

## Test Pyramid

1. Unit tests: deterministic logic, risk calculations, schema validators.
2. Contract tests: event schemas and API compatibility.
3. Integration tests: service interactions and state transitions.
4. Replay tests: deterministic backtesting and drift checks.
5. End-to-end tests: exchange sandbox workflow, recorder, operator controls.
6. Reliability tests: outage simulation, stale data, cancellation races.
7. Performance tests: latency and queue throughput under sustained load.

## Suite Definitions

1. Unit (`tests/unit`)
- Runtime state machines.
- Backtest job manager transitions.
- Recorder retention/compaction behavior.

2. Integration (`tests/integration`)
- Control-plane HTTP surface and payload compatibility.
- Replay to execution wiring and risk gate outcomes.
- Worker reconciliation and lifecycle transitions.

3. Replay (`tests/replay`)
- Deterministic replay result hashing.
- Recorded data backtest consistency.
- Input validation and canonical ordering behavior.

4. Contract (`contracts` + validator)
- Event schema validation across samples.
- OpenAPI compatibility checks against implemented endpoints.
- Non-breaking evolution rules for versioned contract files.

## Mandatory Gates

- No merge on failed contract tests.
- No merge on failed replay determinism tests.
- No release on failed risk/compliance regression tests.
- No merge on failed async backtest lifecycle tests.
- No release when queue metrics/reporting endpoints regress.

## Async Backtest Quality Gates

1. Status lifecycle
- `queued -> running -> succeeded|failed|canceled` transitions validated.
- `canceling` transition behavior validated under running-job cancellation.

2. Progress reporting
- `progress_pct` is monotonic.
- `progress_stage` is present in status/list responses.
- Completion sets progress to 100 percent on success.

3. Durability
- Job history survives control-plane restart.
- History retention bounds are enforced.

4. Operations APIs
- Single-job export (`json|csv`) correctness.
- Jobs list export correctness.
- Bulk cancellation endpoint response contract.
- Queue metrics endpoint status counts and queue depth.

## Replay-Specific Tests

- Same dataset + config yields equal result hash.
- Out-of-order event dataset produces same sorted replay behavior.
- Simulated partial fills and slippage are deterministic under fixed seed.

## Data Recording Validation

1. Recorder health and stale detection behavior.
2. Cursor-resume continuity after restart.
3. Daily partition correctness for month-scale ranges.
4. Retention pruning and compaction idempotency.

## Performance Tests

- Event throughput tests.
- Strategy fan-out tests.
- Latency budget tests for signal-to-submit path.

## Exit Criteria

1. All required suites pass in CI on protected branches.
2. No unresolved critical or high severity defects in execution/risk paths.
3. Contract changes include versioning and compatibility notes.
4. Replay determinism checks pass on representative month-scale datasets.
