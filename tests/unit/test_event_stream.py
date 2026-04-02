from pathlib import Path

from strategy_engine.event_stream import FileTopicStreamBus


def test_topic_stream_publish_consume_roundtrip(tmp_path: Path) -> None:
    bus = FileTopicStreamBus(tmp_path)

    off = bus.publish("orders", {"event_id": "1", "x": 1})
    assert off == 1

    off = bus.publish("orders", {"event_id": "2", "x": 2})
    assert off == 2

    events, new_off = bus.consume("orders", offset=0, max_items=10)
    assert len(events) == 2
    assert new_off == 2

    tail, tail_off = bus.consume("orders", offset=new_off, max_items=10)
    assert tail == []
    assert tail_off == 2
