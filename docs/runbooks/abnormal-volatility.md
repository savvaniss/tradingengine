# Runbook: Abnormal Volatility

## Trigger

- Volatility regime detector breaches configured threshold.

## Actions

1. Raise minimum strategy confidence threshold.
2. Reduce max order size and leverage envelopes.
3. Increase slippage guard strictness.
4. Disable non-essential strategy classes.
5. Monitor risk breach events in real time.
