from decimal import Decimal

from strategy_engine.exchange import InMemoryExchangeSimulator, OrderRequest


def test_exchange_simulator_submit_and_cancel() -> None:
    sim = InMemoryExchangeSimulator()

    ack = sim.submit_order(
        OrderRequest(symbol="BTCUSDT", side="BUY", quantity=Decimal("0.1"), price=Decimal("65000"))
    )
    assert ack.status == "ACKNOWLEDGED"

    cancel = sim.cancel_order(ack.order_id)
    assert cancel.status == "CANCELED"


def test_exchange_simulator_cancel_unknown_order() -> None:
    sim = InMemoryExchangeSimulator()
    cancel = sim.cancel_order("sim-999")
    assert cancel.status == "UNKNOWN"
