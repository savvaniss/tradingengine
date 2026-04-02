from pathlib import Path

from strategy_engine.recorded_market_data import RecordedMarketDataStore


def test_recorded_store_partitions_by_day(tmp_path: Path) -> None:
    store = RecordedMarketDataStore(tmp_path)
    store.append_price(symbol="BTCUSDT", timestamp_ms=1704067199000, price=50000.0, source="test")
    store.append_price(symbol="BTCUSDT", timestamp_ms=1704067201000, price=50010.0, source="test")

    files = sorted((tmp_path / "BTCUSDT").glob("*.ndjson"))
    assert len(files) == 2


def test_recorded_store_load_range_filters_and_sorts(tmp_path: Path) -> None:
    store = RecordedMarketDataStore(tmp_path)
    store.append_price(symbol="ETHUSDT", timestamp_ms=10, price=100.0, source="test")
    store.append_price(symbol="ETHUSDT", timestamp_ms=30, price=300.0, source="test")
    store.append_price(symbol="ETHUSDT", timestamp_ms=20, price=200.0, source="test")

    rows = store.load_range(symbol="ETHUSDT", start_ms=15, end_ms=30)
    assert [r["timestamp"] for r in rows] == [20, 30]
    assert [r["price"] for r in rows] == [200.0, 300.0]


def test_recorded_store_prunes_old_partitions(tmp_path: Path) -> None:
    symbol_dir = tmp_path / "BTCUSDT"
    symbol_dir.mkdir(parents=True)
    (symbol_dir / "2025-01-01.ndjson").write_text('{"timestamp":1,"price":1}\n', encoding="utf-8")
    (symbol_dir / "2026-04-01.ndjson").write_text('{"timestamp":2,"price":2}\n', encoding="utf-8")

    store = RecordedMarketDataStore(tmp_path)
    pruned = store.prune_older_than(symbol="BTCUSDT", keep_days=30, now_epoch_s=1775203200)  # 2026-04-02 UTC
    assert pruned == 1
    assert (symbol_dir / "2025-01-01.ndjson").exists() is False
    assert (symbol_dir / "2026-04-01.ndjson").exists() is True


def test_recorded_store_compacts_duplicate_timestamps(tmp_path: Path) -> None:
    symbol_dir = tmp_path / "BTCUSDT"
    symbol_dir.mkdir(parents=True)
    day_file = symbol_dir / "2026-04-02.ndjson"
    day_file.write_text(
        '{"timestamp":10,"price":100,"symbol":"BTCUSDT","source":"a"}\n'
        '{"timestamp":10,"price":101,"symbol":"BTCUSDT","source":"b"}\n'
        '{"timestamp":11,"price":102,"symbol":"BTCUSDT","source":"c"}\n',
        encoding="utf-8",
    )

    store = RecordedMarketDataStore(tmp_path)
    dropped = store.compact_day(symbol="BTCUSDT", day_key="2026-04-02")
    assert dropped == 1

    rows = day_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(rows) == 2
    assert '"price": 101.0' in rows[0]