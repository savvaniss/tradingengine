from decimal import Decimal
from pathlib import Path

from strategy_engine.event_bus import NdjsonFileEventPublisher
from strategy_engine.event_store import load_ndjson_events
from strategy_engine.event_stream import FileTopicStreamBus
from strategy_engine.exchange import InMemoryExchangeSimulator
from strategy_engine.market_feed import consume_market_prices
from strategy_engine.risk import PreTradeRiskConfig
from strategy_engine.schema_runtime import RuntimeEventValidator
from strategy_engine.signal_execution import execute_signals
from strategy_engine.strategy_supervisor import StrategySupervisor, make_deterministic_signal


def test_market_feed_to_execution_end_to_end(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    validator = RuntimeEventValidator(root)
    publisher = NdjsonFileEventPublisher(tmp_path / "events.ndjson", validator=validator)

    bus = FileTopicStreamBus(tmp_path / "streams")
    bus.publish("market-events", {"event_type": "market.candle", "symbol": "BTCUSDT", "close": 50000.0})

    batch = consume_market_prices(bus, topic="market-events", offset=0)
    supervisor = StrategySupervisor(event_publisher=publisher)
    supervisor.register("s-btc", "BTCUSDT", make_deterministic_signal)
    signals = supervisor.run_cycle(batch.prices_by_symbol)

    outcomes = execute_signals(
        signals,
        adapter=InMemoryExchangeSimulator(),
        risk_config=PreTradeRiskConfig(
            max_notional_per_order=Decimal("1000"),
            max_symbol_exposure=Decimal("5000"),
            max_leverage=Decimal("3"),
            max_slippage_bps=Decimal("50"),
        ),
        event_publisher=publisher,
    )

    assert len(signals) == 1
    assert len(outcomes) == 1
    assert outcomes[0].accepted is True

    stored = load_ndjson_events(tmp_path / "events.ndjson")
    event_types = [item.event_type for item in stored]
    assert "strategy.signal.generated" in event_types
    assert "risk.pretrade.evaluated" in event_types
    assert "execution.order.lifecycle" in event_types