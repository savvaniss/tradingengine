# Bounded Contexts

## Core Contexts

### Market Data Context

Responsibility:
- Connect to exchange feeds.
- Normalize market payloads into canonical schemas.
- Maintain orderbook and candle pipelines.

Owned Artifacts:
- Orderbook snapshots and deltas.
- Candle events.
- Feed quality metrics.

### Strategy Context

Responsibility:
- Execute strategy logic in isolated workers.
- Emit scored trade intents.
- Support parameterized strategy execution.

Owned Artifacts:
- Strategy config versions.
- Signal events with confidence and metadata.

### Execution Context

Responsibility:
- Translate intents into executable orders.
- Manage order state machine.
- Handle retries and idempotency.

Owned Artifacts:
- Order commands.
- Order/fill lifecycle events.

### Risk Context

Responsibility:
- Enforce portfolio, leverage, slippage, and concentration limits.
- Provide pre-trade allow/deny decisions.
- Trigger circuit breakers.

Owned Artifacts:
- Risk evaluations.
- Risk breach events.

### Compliance Context

Responsibility:
- Persist immutable audit trails.
- Enforce compliance controls and produce exports.
- Integrate KYC/AML statuses where required.

Owned Artifacts:
- Audit records.
- Compliance reports.

### Replay/Backtesting Context

Responsibility:
- Ingest historical and recorded sessions.
- Replay event streams with deterministic timing controls.
- Simulate execution with configured fee/slippage models.

Owned Artifacts:
- Replay session manifests.
- Backtest runs and metrics.

## Context Interaction Rules

1. Inter-context communication is event-first, versioned, and contract-validated.
2. No context directly mutates another context's persistence model.
3. All critical state transitions are emitted as immutable events.
4. Time-sensitive contexts use explicit clock abstractions.
