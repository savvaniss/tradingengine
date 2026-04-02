from strategy_engine.market_recorder_monitor import RecorderMetrics


def test_recorder_metrics_health_ok_and_degraded() -> None:
    metrics = RecorderMetrics()
    metrics.update_success(points_written=5, next_start_ms=1234, now_epoch_s=100.0)

    healthy = metrics.as_health(running=True, now_epoch_s=200.0, stale_threshold_seconds=300.0)
    assert healthy["status"] == "ok"
    assert healthy["stale"] is False

    degraded = metrics.as_health(running=True, now_epoch_s=500.0, stale_threshold_seconds=300.0)
    assert degraded["status"] == "degraded"
    assert degraded["stale"] is True


def test_recorder_metrics_prometheus_includes_stale_and_errors() -> None:
    metrics = RecorderMetrics()
    metrics.update_success(points_written=0, next_start_ms=1000, now_epoch_s=1.0)
    metrics.update_error()
    metrics.update_maintenance(pruned_files=2, compacted_runs=1, dropped_points=7)

    body = metrics.as_prometheus(now_epoch_s=10.0, stale_threshold_seconds=5.0)
    assert "trading_market_recorder_error_total 1" in body
    assert "trading_market_recorder_stale 0" in body
    assert "trading_market_recorder_pruned_files_total 2" in body
    assert "trading_market_recorder_compacted_runs_total 1" in body
    assert "trading_market_recorder_dropped_points_total 7" in body