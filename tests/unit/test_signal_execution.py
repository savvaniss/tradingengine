from decimal import Decimal

from strategy_engine.event_bus import InMemoryEventPublisher
from strategy_engine.exchange import InMemoryExchangeSimulator
from strategy_engine.risk import PreTradeRiskConfig
from strategy_engine.signal_execution import execute_signals


def _risk() -> PreTradeRiskConfig:
    return PreTradeRiskConfig(
        max_notional_per_order=Decimal("1000"),
        max_symbol_exposure=Decimal("5000"),
        max_leverage=Decimal("3"),
        max_slippage_bps=Decimal("50"),
    )


def test_execute_signals_submits_buy_and_sell_ignores_hold() -> None:
    publisher = InMemoryEventPublisher(events=[])
    adapter = InMemoryExchangeSimulator()
    signals = (
        {
            "event_type": "strategy.signal.generated",
            "symbol": "BTCUSDT",
            "side": "BUY",
            "features": {"price": 50000.0},
        },
        {
            "event_type": "strategy.signal.generated",
            "symbol": "ETHUSDT",
            "side": "SELL",
            "features": {"price": 3000.0},
        },
        {
            "event_type": "strategy.signal.generated",
            "symbol": "XRPUSDT",
            "side": "HOLD",
            "features": {"price": 0.5},
        },
    )

    outcomes = execute_signals(signals, adapter=adapter, risk_config=_risk(), event_publisher=publisher)
    assert len(outcomes) == 2
    assert outcomes[0].accepted is True
    assert outcomes[1].accepted is True

    # 2 outcomes x (risk event + lifecycle event)
    assert len(publisher.events) == 4


def test_execute_signals_drops_invalid_payloads() -> None:
    outcomes = execute_signals(
        (
            {"side": "BUY", "symbol": "BTCUSDT", "features": {}},
            {"side": "BUY", "features": {"price": 1.0}},
        ),
        adapter=InMemoryExchangeSimulator(),
        risk_config=_risk(),
    )
    assert outcomes == ()