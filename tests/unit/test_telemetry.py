from strategy_engine.telemetry import RuntimeTelemetry


def test_runtime_telemetry_tracks_market_and_counts() -> None:
    telemetry = RuntimeTelemetry(max_points_per_symbol=3)
    telemetry.update_market_prices({"BTCUSDT": 50000.0})
    telemetry.add_signals(2)
    telemetry.add_execution_outcomes(attempts=2, accepted=1, blocked=1)

    snap = telemetry.snapshot()
    assert snap["market_latest"]["BTCUSDT"] == 50000.0
    assert snap["signal_count"] == 2
    assert snap["execution"]["attempts"] == 2
    assert snap["execution"]["accepted"] == 1
    assert snap["execution"]["blocked"] == 1


def test_runtime_telemetry_history_is_bounded() -> None:
    telemetry = RuntimeTelemetry(max_points_per_symbol=2)
    telemetry.update_market_prices({"BTCUSDT": 1.0})
    telemetry.update_market_prices({"BTCUSDT": 2.0})
    telemetry.update_market_prices({"BTCUSDT": 3.0})

    snap = telemetry.snapshot()
    history = snap["market_history"]["BTCUSDT"]
    assert len(history) == 2
    assert history[0]["price"] == 2.0
    assert history[1]["price"] == 3.0