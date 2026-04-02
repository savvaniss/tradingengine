# Runbook: Stuck Order

## Trigger

- Order remains in uncertain state past timeout.

## Actions

1. Query exchange order status with retry policy.
2. Reconcile local state with exchange response.
3. If unknown, issue cancel request and track response.
4. Freeze strategy for symbol until state resolved.
5. Record audit event with root cause tag.
