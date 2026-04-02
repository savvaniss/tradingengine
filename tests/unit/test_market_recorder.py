from pathlib import Path

from strategy_engine.market_data_recording import BinanceKline
from strategy_engine.market_recorder import record_once
from strategy_engine.market_recorder_state import load_recorder_cursor, save_recorder_cursor
from strategy_engine.recorded_market_data import RecordedMarketDataStore


class _FakeClient:
    def fetch_klines(
        self,
        *,
        symbol: str,
        interval: str,
        start_time_ms: int,
        end_time_ms: int | None = None,
        limit: int = 1000,
    ) -> list[BinanceKline]:
        _ = symbol, interval, end_time_ms, limit
        return [
            BinanceKline(open_time_ms=1, close_time_ms=start_time_ms, close_price=1.0),
            BinanceKline(open_time_ms=2, close_time_ms=start_time_ms + 60_000, close_price=2.0),
        ]


def test_recorder_state_roundtrip(tmp_path: Path) -> None:
    state_file = tmp_path / "recorder-state.json"
    assert load_recorder_cursor(state_file) is None
    save_recorder_cursor(state_file, 123)
    assert load_recorder_cursor(state_file) == 123


def test_record_once_updates_cursor_and_writes_points(tmp_path: Path) -> None:
    store = RecordedMarketDataStore(tmp_path / "data")
    out = record_once(
        store=store,
        client=_FakeClient(),
        symbol="BTCUSDT",
        interval="1m",
        start_time_ms=1_000,
        request_limit=1000,
        source="test",
    )

    assert out.points_written == 2
    assert out.next_start_ms == 61_001

    rows = store.load_range("BTCUSDT", start_ms=0, end_ms=1_000_000)
    assert len(rows) == 2
    assert rows[0]["price"] == 1.0
    assert rows[1]["price"] == 2.0