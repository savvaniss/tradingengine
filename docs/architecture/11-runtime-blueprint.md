# Runtime Blueprint

## Scope

This blueprint defines runtime behavior for control-plane asynchronous backtests, live trading isolation boundaries, and deterministic replay execution.

## Runtime Components

1. Control Plane API
- Accepts operational commands and backtest requests.
- Owns async job state machine and retention policy.
- Exposes telemetry, health, and job endpoints.

2. Backtest Job Manager
- Accepts async recorded-data backtest jobs.
- Runs jobs in background worker threads.
- Persists job snapshots to NDJSON for restart durability.
- Enforces bounded history by max jobs and max age.

3. Replay Engine
- Deterministic processing of ordered market events.
- Produces stable result hash for same inputs.
- Emits progress callback updates `(processed, total, stage)`.

4. Recorded Data Store
- Daily partitioned market data by symbol.
- Supports month-scale range queries.
- Feeds replay engine with deterministic ordering.

## Async Backtest Lifecycle

1. `queued`
- Job accepted and persisted.
- Progress defaults to `0 / 0`, stage `queued`.

2. `running`
- Worker starts execution.
- Progress stage moves to `running` or `replay` based on callback state.

3. Terminal states
- `succeeded`: result stored and progress set to `100%`, stage `completed`.
- `failed`: error traceback persisted, stage `failed`.
- `canceled`: cancellation accepted before completion, stage `canceled`.

4. Transitional state
- `canceling`: cancellation requested while running.

## Progress Semantics

Progress fields are part of the job status contract:
- `progress_processed`: processed event count.
- `progress_total`: total event count if known.
- `progress_pct`: monotonic percent in `[0, 100]`.
- `progress_stage`: human-readable phase (`queued`, `starting`, `running`, `replay`, `completed`, `failed`, `canceled`, `canceling`).

Rules:
- Percent is monotonic and never decreases.
- Percent becomes `100` only on success completion.
- Unknown totals remain `0` until the runtime can compute cardinality.

## Isolation Rules

1. Live trading and replay are logically isolated.
- Replay backtests never submit live orders.
- Replay execution state is separate from live position state.

2. Control and data-plane separation.
- API and supervisory operations run in control plane.
- Market ingestion and strategy execution run in data plane.

3. Compliance and audit independence.
- Job history and telemetry history survive process restart.
- Export endpoints allow audit extraction without direct storage access.

## API Surface (Runtime-relevant)

- `GET /health`
- `GET /telemetry`
- `GET /telemetry/history`
- `GET /telemetry/analytics`
- `POST /backtests/recorded/jobs`
- `GET /backtests/recorded/jobs`
- `GET /backtests/recorded/jobs/{jobId}`
- `POST /backtests/recorded/jobs/{jobId}/cancel`
- `POST /backtests/recorded/jobs/cancel-all`
- `GET /backtests/recorded/jobs/{jobId}/export?format=json|csv`
- `GET /backtests/recorded/jobs/export?format=json|csv`
- `GET /backtests/recorded/jobs/metrics`

## Failure Handling

1. Process restart during running jobs
- Job snapshots survive restart.
- In-flight jobs are represented by persisted lifecycle state.
- Operators can re-submit workloads deterministically.

2. Invalid request payload
- Control plane returns `400` with validation detail.

3. Missing job id
- Control plane returns `404` with error payload.

4. Export and metrics fallback
- If job manager is unavailable, control plane returns `503`.

## Capacity and Concurrency

1. Queue depth signal
- `queue_depth = queued + running + canceling`.
- Used for operator visibility and autoscaling signals.

2. Worker model
- Threaded background workers execute jobs.
- Avoids API request blocking for long windows.

3. History bounds
- `max_history_jobs` controls snapshot cardinality.
- `max_history_age_days` controls retention duration.

## Operational Invariants

1. Job identifiers are unique.
2. State transitions are forward-only except cancellation race resolution.
3. Exports are read-only and do not mutate job state.
4. Progress updates are persisted for operator polling continuity.
