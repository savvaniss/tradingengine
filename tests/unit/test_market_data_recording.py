from pathlib import Path

from strategy_engine.market_data_recording import BinanceKline, record_klines_range
from strategy_engine.recorded_market_data import RecordedMarketDataStore


class _FakeClient:
    def __init__(self) -> None:
        self.calls: list[int] = []

    def fetch_klines(
        self,
        *,
        symbol: str,
        interval: str,
        start_time_ms: int,
        end_time_ms: int | None = None,
        limit: int = 1000,
    ) -> list[BinanceKline]:
        self.calls.append(start_time_ms)
        if start_time_ms == 100:
            return [
                BinanceKline(open_time_ms=1, close_time_ms=120, close_price=10.0),
                BinanceKline(open_time_ms=2, close_time_ms=140, close_price=11.0),
            ]
        if start_time_ms == 141:
            return [
                BinanceKline(open_time_ms=3, close_time_ms=160, close_price=12.0),
            ]
        return []


def test_record_klines_range_writes_records(tmp_path: Path) -> None:
    store = RecordedMarketDataStore(tmp_path)
    client = _FakeClient()

    written = record_klines_range(
        store=store,
        client=client,
        symbol="BTCUSDT",
        interval="1m",
        start_time_ms=100,
        end_time_ms=170,
        throttle_seconds=0,
    )

    assert written == 3
    rows = store.load_range("BTCUSDT", 100, 170)
    assert len(rows) == 3
    assert rows[-1]["price"] == 12.0