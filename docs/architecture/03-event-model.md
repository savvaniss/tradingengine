# Event Model

## Event Design Principles

- Immutable payloads.
- Versioned event types.
- Strongly typed schemas.
- Idempotency keys for command handlers.
- Trace and causation metadata for debugging.

## Required Metadata

Each event includes:
- `event_id`
- `event_type`
- `event_version`
- `occurred_at`
- `source_service`
- `trace_id`
- `correlation_id`
- `causation_id`

## Critical Event Streams

1. `market.tick.v1`
2. `market.orderbook.delta.v1`
3. `market.candle.v1`
4. `strategy.signal.generated.v1`
5. `risk.pretrade.evaluated.v1`
6. `execution.order.submitted.v1`
7. `execution.order.updated.v1`
8. `execution.fill.received.v1`
9. `portfolio.position.updated.v1`
10. `compliance.audit.recorded.v1`
11. `replay.run.completed.v1`

## Ordering and Delivery

- At-least-once delivery is acceptable when handlers are idempotent.
- Per symbol and exchange partitions preserve local ordering.
- Exactly-once side effects are achieved via idempotency stores.

## Contract Governance

- Any schema change requires version increment.
- Breaking changes require dual-publish window and migration plan.
- Contract tests are mandatory in CI.
