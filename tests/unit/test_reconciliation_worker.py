from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from strategy_engine.event_bus import InMemoryEventPublisher
from strategy_engine.exchange import InMemoryExchangeSimulator, OrderAck, OrderRequest
from strategy_engine.reconciliation_worker import OrderReconciliationWorker


def test_reconcile_emits_on_status_change_and_untracks_terminal() -> None:
    adapter = InMemoryExchangeSimulator()
    publisher = InMemoryEventPublisher(events=[])
    worker = OrderReconciliationWorker()

    submitted = adapter.submit_order(
        OrderRequest(
            symbol="BTCUSDT",
            side="BUY",
            quantity=Decimal("0.01"),
            price=Decimal("50000"),
        )
    )
    assert submitted.status == "ACKNOWLEDGED"

    worker.track(submitted.order_id, symbol="BTCUSDT", initial_status="ACKNOWLEDGED")

    first = worker.reconcile_once(adapter, event_publisher=publisher)
    assert first.emitted_count == 0
    assert first.remaining_open_count == 1

    canceled = adapter.cancel_order(submitted.order_id)
    assert canceled.status == "CANCELED"

    second = worker.reconcile_once(adapter, event_publisher=publisher)
    assert second.emitted_count == 1
    assert second.remaining_open_count == 0
    assert second.emitted_events[0]["event_type"] == "execution.order.lifecycle"
    assert second.emitted_events[0]["status"] == "CANCELED"
    assert len(publisher.events) == 1


@dataclass
class _UnknownStatusAdapter:
    def submit_order(self, request: OrderRequest) -> OrderAck:
        return OrderAck(order_id="x-1", status="ACKNOWLEDGED")

    def cancel_order(self, order_id: str) -> OrderAck:
        return OrderAck(order_id=order_id, status="CANCELED")

    def get_order_status(self, order_id: str) -> OrderAck:
        return OrderAck(order_id=order_id, status="UNKNOWN")


def test_reconcile_ignores_unknown_status_values() -> None:
    adapter = _UnknownStatusAdapter()
    publisher = InMemoryEventPublisher(events=[])
    worker = OrderReconciliationWorker()

    worker.track("x-1", symbol="BTCUSDT", initial_status="ACKNOWLEDGED")
    out = worker.reconcile_once(adapter, event_publisher=publisher)

    assert out.emitted_count == 0
    assert out.remaining_open_count == 1
    assert publisher.events == []