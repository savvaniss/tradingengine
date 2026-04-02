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


def test_runtime_telemetry_tracks_equity_curve() -> None:
    telemetry = RuntimeTelemetry(initial_cash=1000.0, max_points_per_symbol=10)
    telemetry.record_execution_fill(symbol="BTCUSDT", side="BUY", quantity=1.0, price=100.0)
    telemetry.update_market_prices({"BTCUSDT": 120.0})
    telemetry.update_market_prices({"BTCUSDT": 90.0})
    telemetry.record_execution_fill(symbol="BTCUSDT", side="SELL", quantity=0.5, price=120.0)

    snap = telemetry.snapshot()
    assert snap["portfolio"]["cash"] == 960.0
    assert snap["portfolio"]["positions"]["BTCUSDT"] == 0.5
    assert snap["portfolio"]["equity"] == 1020.0
    assert snap["drawdown"]["max_pct"] < 0
    assert len(snap["equity_history"]) >= 3


def test_runtime_telemetry_tracks_strategy_pnl() -> None:
    telemetry = RuntimeTelemetry(initial_cash=1000.0, max_points_per_symbol=10)
    telemetry.record_execution_fill(
        symbol="BTCUSDT",
        side="BUY",
        quantity=1.0,
        price=100.0,
        strategy_id="alpha",
    )
    telemetry.record_execution_fill(
        symbol="BTCUSDT",
        side="SELL",
        quantity=1.0,
        price=100.0,
        strategy_id="beta",
    )
    telemetry.update_market_prices({"BTCUSDT": 110.0})

    snap = telemetry.snapshot()
    by_id = {row["strategy_id"]: row for row in snap["strategy_pnl"]}
    assert by_id["alpha"]["equity"] == 10.0
    assert by_id["beta"]["equity"] == -10.0