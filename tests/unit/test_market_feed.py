from pathlib import Path

from strategy_engine.event_stream import FileTopicStreamBus
from strategy_engine.market_feed import consume_market_prices, extract_price


def test_extract_price_supports_close_and_price_fields() -> None:
    out1 = extract_price({"symbol": "BTCUSDT", "close": 50100.5})
    assert out1 == ("BTCUSDT", 50100.5)

    out2 = extract_price({"symbol": "ETHUSDT", "price": 3005})
    assert out2 == ("ETHUSDT", 3005.0)

    out3 = extract_price({"symbol": "XRPUSDT"})
    assert out3 is None


def test_consume_market_prices_from_topic_stream(tmp_path: Path) -> None:
    bus = FileTopicStreamBus(tmp_path)
    bus.publish("market-events", {"symbol": "BTCUSDT", "close": 50000.0})
    bus.publish("market-events", {"symbol": "ETHUSDT", "price": 3000.0})
    bus.publish("market-events", {"symbol": "BTCUSDT", "close": 50010.0})

    batch = consume_market_prices(bus, topic="market-events", offset=0)
    assert batch.consumed_count == 3
    assert batch.next_offset == 3
    assert batch.prices_by_symbol["BTCUSDT"] == 50010.0
    assert batch.prices_by_symbol["ETHUSDT"] == 3000.0