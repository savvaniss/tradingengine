from strategy_engine.backtesting import run_backtest


def test_backtest_is_deterministic_for_same_input() -> None:
    events = [
        {"timestamp": 1, "price": 100.0},
        {"timestamp": 2, "price": 101.0},
        {"timestamp": 3, "price": 102.0},
    ]

    left = run_backtest(events, initial_cash=100.0)
    right = run_backtest(events, initial_cash=100.0)

    assert left == right


def test_backtest_orders_events_by_timestamp() -> None:
    events = [
        {"timestamp": 3, "price": 102.0},
        {"timestamp": 1, "price": 100.0},
        {"timestamp": 2, "price": 101.0},
    ]

    result = run_backtest(events, initial_cash=100.0)

    assert result.trades_executed == 3
    assert result.final_cash == 99.0
