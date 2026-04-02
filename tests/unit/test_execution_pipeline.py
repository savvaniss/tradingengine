from decimal import Decimal

from strategy_engine.event_bus import InMemoryEventPublisher
from strategy_engine.execution_pipeline import ExecutionInput, reconcile_order_status, submit_with_risk_gate
from strategy_engine.exchange import InMemoryExchangeSimulator
from strategy_engine.risk import PreTradeRiskConfig


def _cfg() -> PreTradeRiskConfig:
    return PreTradeRiskConfig(
        max_notional_per_order=Decimal("1000"),
        max_symbol_exposure=Decimal("5000"),
        max_leverage=Decimal("3"),
        max_slippage_bps=Decimal("50"),
    )


def test_pipeline_submits_when_risk_allows() -> None:
    publisher = InMemoryEventPublisher(events=[])
    out = submit_with_risk_gate(
        InMemoryExchangeSimulator(),
        _cfg(),
        ExecutionInput(
            symbol="BTCUSDT",
            side="BUY",
            quantity=Decimal("0.01"),
            price=Decimal("50000"),
            symbol_exposure_after_order=Decimal("1000"),
            leverage_after_order=Decimal("1.2"),
            slippage_bps=Decimal("10"),
        ),
        event_publisher=publisher,
    )

    assert out.accepted
    assert out.order_ack is not None
    assert len(out.emitted_events) == 2
    assert out.emitted_events[0]["event_type"] == "risk.pretrade.evaluated"
    assert out.emitted_events[1]["event_type"] == "execution.order.lifecycle"
    assert len(publisher.events) == 2


def test_pipeline_blocks_when_risk_denies() -> None:
    publisher = InMemoryEventPublisher(events=[])
    out = submit_with_risk_gate(
        InMemoryExchangeSimulator(),
        _cfg(),
        ExecutionInput(
            symbol="BTCUSDT",
            side="BUY",
            quantity=Decimal("2"),
            price=Decimal("1000"),
            symbol_exposure_after_order=Decimal("1000"),
            leverage_after_order=Decimal("1.2"),
            slippage_bps=Decimal("10"),
        ),
        event_publisher=publisher,
    )

    assert not out.accepted
    assert out.order_ack is None
    assert out.reason == "max_notional_per_order_exceeded"
    assert len(out.emitted_events) == 1
    assert out.emitted_events[0]["event_type"] == "risk.pretrade.evaluated"
    assert len(publisher.events) == 1


def test_pipeline_reconcile_emits_followup_lifecycle_event() -> None:
    publisher = InMemoryEventPublisher(events=[])
    sim = InMemoryExchangeSimulator()

    submitted = submit_with_risk_gate(
        sim,
        _cfg(),
        ExecutionInput(
            symbol="BTCUSDT",
            side="BUY",
            quantity=Decimal("0.01"),
            price=Decimal("50000"),
            symbol_exposure_after_order=Decimal("1000"),
            leverage_after_order=Decimal("1.2"),
            slippage_bps=Decimal("10"),
        ),
        event_publisher=publisher,
    )

    assert submitted.order_ack is not None
    order_id = submitted.order_ack.order_id

    canceled = sim.cancel_order(order_id)
    assert canceled.status == "CANCELED"

    reconciled = reconcile_order_status(
        sim,
        order_id=order_id,
        symbol="BTCUSDT",
        event_publisher=publisher,
    )

    assert reconciled.order_ack.status == "CANCELED"
    assert len(reconciled.emitted_events) == 1
    assert reconciled.emitted_events[0]["event_type"] == "execution.order.lifecycle"
    assert reconciled.emitted_events[0]["status"] == "CANCELED"
    assert len(publisher.events) == 3
