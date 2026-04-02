# Data Architecture

## Storage Plan

### Operational Database (PostgreSQL)

Stores:
- Accounts, positions, open orders, strategy configs, risk state snapshots.

Characteristics:
- Transactional integrity.
- Strict constraints and indexes.

### Time-Series Store

Stores:
- Ticks, candles, indicators, latency metrics.

Characteristics:
- Time-window query optimization.
- Retention and downsampling policies.

### Event Store

Stores:
- Immutable domain event history for replay and audit.

Characteristics:
- Append-only.
- Replay and forensic support.

## Data Retention

- Raw ticks: high retention cost, tiered archival after policy threshold.
- Audit events: long retention according to compliance requirements.
- Replay datasets: immutable and checksummed.

## Recovery

1. Restore operational snapshot.
2. Rebuild state from event stream after snapshot watermark.
3. Reconcile with exchanges at startup.

## Data Quality Controls

- Sequence checks for orderbook deltas.
- Null and range validations.
- Clock drift alerts.
- Schema validation in ingest pipelines.
