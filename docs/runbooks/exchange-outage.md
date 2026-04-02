# Runbook: Exchange Outage

## Trigger

- Adapter health check failures exceed threshold.
- Sustained API and websocket errors for a target exchange.

## Actions

1. Mark exchange as degraded in routing layer.
2. Stop new orders for impacted symbols/exchange.
3. Cancel stale open orders if API available.
4. Shift routing to healthy exchanges if configured.
5. Alert operators and log incident timeline.

## Recovery

1. Re-enable exchange in read-only mode.
2. Validate orderbook consistency and latency.
3. Resume trading with staged symbol rollout.
