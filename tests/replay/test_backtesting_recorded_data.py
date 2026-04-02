from pathlib import Path

from strategy_engine.backtesting import run_backtest_from_recorded_data
from strategy_engine.recorded_market_data import RecordedMarketDataStore


def test_backtest_from_recorded_data(tmp_path: Path) -> None:
    store = RecordedMarketDataStore(tmp_path)
    store.append_price(symbol="BTCUSDT", timestamp_ms=1, price=100.0, source="test")
    store.append_price(symbol="BTCUSDT", timestamp_ms=2, price=101.0, source="test")
    store.append_price(symbol="BTCUSDT", timestamp_ms=3, price=102.0, source="test")

    result = run_backtest_from_recorded_data(
        data_root=tmp_path,
        symbol="BTCUSDT",
        start_ms=1,
        end_ms=3,
        initial_cash=100.0,
    )

    assert result.trades_executed == 3
    assert result.final_cash == 99.0