# Backtest Jobs Operations

## Purpose

Operate asynchronous recorded-data backtests reliably for long windows and export outcomes for reporting.

## Control-Plane Settings

- `--backtest-jobs-file`: NDJSON persistence path for job history.
- `--backtest-jobs-max-history`: maximum number of jobs to retain.
- `--backtest-jobs-max-age-days`: retention age window for job history.

## API Workflow

1. Submit:

```bash
curl -s -X POST http://127.0.0.1:8081/backtests/recorded/jobs \
  -H 'Content-Type: application/json' \
  -d '{"symbol":"BTCUSDT","start_ms":1704067200000,"end_ms":1706745600000,"initial_cash":1000}'
```

2. Poll status:

```bash
curl -s http://127.0.0.1:8081/backtests/recorded/jobs/<job_id>
```

3. List recent jobs:

```bash
curl -s 'http://127.0.0.1:8081/backtests/recorded/jobs?limit=50'
```

4. Cancel queued/running job:

```bash
curl -s -X POST http://127.0.0.1:8081/backtests/recorded/jobs/<job_id>/cancel
```

5. Export completed job summary:

```bash
curl -s 'http://127.0.0.1:8081/backtests/recorded/jobs/<job_id>/export?format=csv'
```

## Incident Handling

1. If jobs stay in `running` too long:
- Verify data root contains expected symbol/day partitions.
- Check control-plane logs for I/O errors.
- Request cancel and resubmit with narrower window.

2. If persistence grows unexpectedly:
- Lower `--backtest-jobs-max-history`.
- Lower `--backtest-jobs-max-age-days`.
- Restart control-plane to apply new retention bounds.

3. If export fails with `409 job_not_completed`:
- Continue polling until `succeeded`, `failed`, or `canceled`.
