from pathlib import Path

from strategy_engine.event_bus import InMemoryEventPublisher
from strategy_engine.event_stream import FileTopicStreamBus
from strategy_engine.market_feed import consume_market_prices
from strategy_engine.strategy_supervisor import StrategySupervisor, make_deterministic_signal


def test_market_feed_drives_strategy_signal_generation(tmp_path: Path) -> None:
    bus = FileTopicStreamBus(tmp_path)
    publisher = InMemoryEventPublisher(events=[])
    supervisor = StrategySupervisor(event_publisher=publisher)
    supervisor.register("s-btc", "BTCUSDT", make_deterministic_signal)

    bus.publish("market-events", {"event_type": "market.candle", "symbol": "BTCUSDT", "close": 50000.0})

    batch = consume_market_prices(bus, topic="market-events", offset=0)
    out = supervisor.run_cycle(batch.prices_by_symbol)

    assert batch.consumed_count == 1
    assert len(out) == 1
    assert out[0]["event_type"] == "strategy.signal.generated"
    assert out[0]["symbol"] == "BTCUSDT"
    assert len(publisher.events) == 1