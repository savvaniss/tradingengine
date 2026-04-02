from datetime import datetime, timedelta, timezone

from strategy_engine.telemetry_history import TelemetryHistoryStore


def _ts(i: int) -> str:
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return (base + timedelta(seconds=i)).isoformat()


def test_telemetry_history_store_append_and_read(tmp_path) -> None:
    store = TelemetryHistoryStore(tmp_path / "telemetry.ndjson")
    store.append({"last_updated": _ts(0), "portfolio": {"equity": 100.0}})
    store.append({"last_updated": _ts(1), "portfolio": {"equity": 101.0}})

    rows = store.read(limit=10)
    assert len(rows) == 2
    assert rows[0]["portfolio"]["equity"] == 100.0
    assert rows[1]["portfolio"]["equity"] == 101.0


def test_telemetry_history_store_analytics(tmp_path) -> None:
    store = TelemetryHistoryStore(tmp_path / "telemetry.ndjson")
    store.append({"last_updated": _ts(0), "portfolio": {"equity": 100.0}})
    store.append({"last_updated": _ts(1), "portfolio": {"equity": 110.0}})
    store.append({"last_updated": _ts(2), "portfolio": {"equity": 90.0}})

    out = store.analytics(limit=10)
    assert out["points"] == 3
    assert out["start_equity"] == 100.0
    assert out["end_equity"] == 90.0
    assert out["return_pct"] == -10.0
    assert out["max_drawdown_pct"] < 0
    assert out["duration_seconds"] == 2.0