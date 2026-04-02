# Risk and Compliance Architecture

## Risk Layers

### Pre-Trade

- Max order size.
- Max symbol exposure.
- Max leverage.
- Slippage ceiling.
- Liquidity checks.

### In-Flight

- Partial fill guardrails.
- Order timeout handling.
- Dynamic volatility controls.

### Portfolio-Level

- Daily loss limits.
- Concentration thresholds.
- Correlation constraints.

## Circuit Breakers

- Feed stale threshold breach.
- Exchange error-rate spike.
- Reconciliation mismatch breach.
- Latency budget exhaustion.

## Compliance Baseline

- Immutable audit trail for all order intents and actions.
- Regulatory export-ready reports.
- KYC/AML status integration points.
- RBAC enforcement and privileged action logging.

## Required Controls

1. Every risk deny decision is logged with rule identifier.
2. Manual override requires dual control and explicit justification.
3. Emergency stop action must propagate across all strategy workers.
