from pathlib import Path
import time

from strategy_engine.control_plane import BacktestJobManager


def test_backtest_job_manager_persists_and_reloads(tmp_path: Path) -> None:
    history_file = tmp_path / "jobs.ndjson"
    manager = BacktestJobManager(
        runner=lambda symbol, start_ms, end_ms, initial_cash: {
            "symbol": symbol,
            "start_ms": start_ms,
            "end_ms": end_ms,
            "initial_cash": initial_cash,
            "result": {"final_cash": 1000.0, "trades_executed": 1, "result_hash": "h"},
        },
        history_file=history_file,
    )

    job = manager.submit(symbol="BTCUSDT", start_ms=1, end_ms=2, initial_cash=1000.0)
    for _ in range(50):
        state = manager.get(job.job_id)
        if state is not None and state.status == "succeeded":
            break
        time.sleep(0.01)

    reloaded = BacktestJobManager(
        runner=lambda symbol, start_ms, end_ms, initial_cash: {},
        history_file=history_file,
    )
    items = reloaded.list(limit=10)
    assert any(item.job_id == job.job_id for item in items)


def test_backtest_job_manager_history_limit_prunes_old_jobs(tmp_path: Path) -> None:
    history_file = tmp_path / "jobs.ndjson"
    manager = BacktestJobManager(
        runner=lambda symbol, start_ms, end_ms, initial_cash: {
            "symbol": symbol,
            "start_ms": start_ms,
            "end_ms": end_ms,
            "initial_cash": initial_cash,
            "result": {"final_cash": 1000.0, "trades_executed": 1, "result_hash": "h"},
        },
        history_file=history_file,
        max_history_jobs=2,
        max_history_age_days=365,
    )

    manager.submit(symbol="BTCUSDT", start_ms=1, end_ms=2, initial_cash=1000.0)
    manager.submit(symbol="ETHUSDT", start_ms=1, end_ms=2, initial_cash=1000.0)
    manager.submit(symbol="XRPUSDT", start_ms=1, end_ms=2, initial_cash=1000.0)
    time.sleep(0.05)

    reloaded = BacktestJobManager(
        runner=lambda symbol, start_ms, end_ms, initial_cash: {},
        history_file=history_file,
        max_history_jobs=2,
        max_history_age_days=365,
    )
    items = reloaded.list(limit=10)
    assert len(items) <= 2


def test_backtest_job_manager_progress_metrics_and_export(tmp_path: Path) -> None:
    history_file = tmp_path / "jobs.ndjson"

    def _runner_with_progress(
        symbol: str,
        start_ms: int,
        end_ms: int,
        initial_cash: float,
        progress_callback,
    ) -> dict:
        progress_callback(0, 2, "running")
        progress_callback(2, 2, "running")
        return {
            "symbol": symbol,
            "start_ms": start_ms,
            "end_ms": end_ms,
            "initial_cash": initial_cash,
            "result": {"final_cash": 1005.0, "trades_executed": 2, "result_hash": "h2"},
        }

    manager = BacktestJobManager(runner=_runner_with_progress, history_file=history_file)
    job = manager.submit(symbol="BTCUSDT", start_ms=1, end_ms=2, initial_cash=1000.0)

    for _ in range(50):
        state = manager.get(job.job_id)
        if state is not None and state.status == "succeeded":
            break
        time.sleep(0.01)

    final_state = manager.get(job.job_id)
    assert final_state is not None
    assert final_state.progress_pct == 100.0
    assert final_state.progress_stage == "completed"

    metrics = manager.metrics()
    assert metrics["total_jobs"] >= 1
    assert metrics["status_counts"]["succeeded"] >= 1

    rows = manager.export_rows(limit=10)
    assert any(row["job_id"] == job.job_id for row in rows)


def test_backtest_job_manager_cancel_all_filters_by_status() -> None:
    def _slow_runner(symbol: str, start_ms: int, end_ms: int, initial_cash: float) -> dict:
        time.sleep(0.05)
        return {
            "symbol": symbol,
            "start_ms": start_ms,
            "end_ms": end_ms,
            "initial_cash": initial_cash,
            "result": {"final_cash": 999.0, "trades_executed": 0, "result_hash": "z"},
        }

    manager = BacktestJobManager(runner=_slow_runner)
    manager.submit(symbol="ETHUSDT", start_ms=1, end_ms=2, initial_cash=1000.0)
    manager.submit(symbol="SOLUSDT", start_ms=1, end_ms=2, initial_cash=1000.0)
    canceled = manager.cancel_all(status_filter="queued")

    assert isinstance(canceled, list)