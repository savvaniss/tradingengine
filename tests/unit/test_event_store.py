from pathlib import Path

from strategy_engine.event_store import load_ndjson_events


def test_load_ndjson_events(tmp_path: Path) -> None:
    path = tmp_path / "events.ndjson"
    path.write_text(
        '{"event_id":"1","event_type":"risk.pretrade.evaluated","x":1}\n'
        '{"event_id":"2","event_type":"execution.order.lifecycle","x":2}\n',
        encoding="utf-8",
    )

    events = load_ndjson_events(path)
    assert len(events) == 2
    assert events[0].event_type == "risk.pretrade.evaluated"


def test_load_ndjson_events_missing_required_fields(tmp_path: Path) -> None:
    path = tmp_path / "events.ndjson"
    path.write_text('{"event_type":"oops"}\n', encoding="utf-8")

    try:
        load_ndjson_events(path)
        assert False, "expected ValueError"
    except ValueError as exc:
        assert "missing event_id/event_type" in str(exc)
