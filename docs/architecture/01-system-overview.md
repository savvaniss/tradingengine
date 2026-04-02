# System Overview

## Objective

Deliver a low-latency, multi-exchange crypto trading platform that supports concurrent algorithms, strict risk/compliance enforcement, real-time operations, and deterministic backtesting from both historical data and recorded live sessions.

## Scope

- Exchange support: Binance, Bybit, OKX, Coinbase
- Strategy support: momentum, mean reversion, market making, arbitrage, grid/DCA
- Runtime model: event-driven, service-oriented
- Deployment model: Docker Compose early, AKS target
- Infrastructure model: Terraform with Azure Verified Modules (AVM)

## Primary Business Capabilities

1. Market data ingestion and normalization.
2. Multi-strategy signal generation in isolation.
3. Risk-gated order execution.
4. Portfolio and lifecycle management.
5. Compliance telemetry and audit export.
6. Deterministic replay and backtesting.
7. Operator terminal with real-time controls.

## Non-Functional Requirements

- Signal-to-submit latency target for critical paths: under 50ms.
- Deterministic replay requirement: same input and configuration yields same output.
- Idempotent order submission and reconciliation.
- Fault containment per strategy, symbol group, and exchange adapter.

## Top-Level Component Map

- Market Data Service (Rust)
- Execution Gateway (Rust)
- Strategy Runtime (Python)
- Risk and Compliance Services
- Replay/Backtesting Service
- Frontend Terminal
- Event and Storage Plane
- Observability and Control Plane
- Infrastructure and Bootstrap Automation
