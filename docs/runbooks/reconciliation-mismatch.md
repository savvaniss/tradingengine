# Runbook: Reconciliation Mismatch

## Trigger

- Startup or periodic reconciliation finds position/order mismatch.

## Actions

1. Pause affected strategy workers.
2. Pull authoritative balances and open orders from exchange.
3. Recompute local state from event store plus authoritative snapshot.
4. Publish correction events.
5. Require operator acknowledgement before resume.
