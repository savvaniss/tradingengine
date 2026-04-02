import pytest

from strategy_engine.backtesting import run_backtest


def test_backtest_rejects_negative_cash() -> None:
    with pytest.raises(ValueError):
        run_backtest([], initial_cash=-1.0)
