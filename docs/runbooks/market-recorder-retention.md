# Market Recorder Retention and Compaction

## Purpose

Operate long-running market-data recording with bounded disk growth while preserving replay quality.

## Defaults

- Retention window: 90 days
- Prune cadence: every 120 recorder cycles
- Compaction cadence: every 240 recorder cycles

## Start Recorder with Policy

```bash
python -m strategy_engine.market_recorder \
  --symbol BTCUSDT \
  --interval 1m \
  --poll-seconds 30 \
  --health-port 9200 \
  --stale-threshold-seconds 300 \
  --retention-days 90 \
  --retention-prune-every-cycles 120 \
  --compact-every-cycles 240 \
  --data-root runtime/market-data \
  --state-file runtime/market-data/recorder-state.json
```

## Health Checks

1. Query health:

```bash
curl -s http://127.0.0.1:9200/health
```

2. Query metrics:

```bash
curl -s http://127.0.0.1:9200/metrics
```

3. Key signals:
- `trading_market_recorder_stale`
- `trading_market_recorder_error_total`
- `trading_market_recorder_pruned_files_total`
- `trading_market_recorder_dropped_points_total`

## Incident Response

1. If stale is `1` and errors are growing:
- Validate exchange connectivity.
- Confirm symbol and interval are valid.
- Check recorder cursor state file for corruption.

2. If disk usage grows unexpectedly:
- Confirm retention args are set.
- Confirm prune counter increases over time.
- Increase prune cadence frequency if needed.

3. If duplicate points appear:
- Confirm compaction cadence is enabled.
- Inspect dropped points counter for activity.

## Recovery

1. Stop recorder.
2. Verify `runtime/market-data/recorder-state.json` cursor.
3. Restart recorder with same symbol/interval and retention flags.
4. Confirm health status returns to `ok` and stale gauge returns to `0`.
