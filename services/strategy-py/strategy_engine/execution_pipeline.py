from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import uuid

from .event_bus import EventPublisher
from .events import make_order_lifecycle_event, make_risk_event
from .exchange import ExchangeAdapter, OrderAck, OrderRequest
from .risk import PreTradeRiskConfig, PreTradeRiskInput, evaluate_pre_trade_risk


@dataclass(frozen=True)
class ExecutionInput:
    symbol: str
    side: str
    quantity: Decimal
    price: Decimal
    symbol_exposure_after_order: Decimal
    leverage_after_order: Decimal
    slippage_bps: Decimal


@dataclass(frozen=True)
class ExecutionOutcome:
    accepted: bool
    reason: str
    order_ack: OrderAck | None
    emitted_events: tuple[dict, ...]


@dataclass(frozen=True)
class ReconciliationOutcome:
    order_ack: OrderAck
    emitted_events: tuple[dict, ...]


def submit_with_risk_gate(
    adapter: ExchangeAdapter,
    risk_config: PreTradeRiskConfig,
    values: ExecutionInput,
    exchange_name: str = "SIMULATED",
    event_publisher: EventPublisher | None = None,
) -> ExecutionOutcome:
    order_notional = values.quantity * values.price
    trace_id = str(uuid.uuid4())
    risk_input = PreTradeRiskInput(
        order_notional=order_notional,
        symbol_exposure_after_order=values.symbol_exposure_after_order,
        leverage_after_order=values.leverage_after_order,
        slippage_bps=values.slippage_bps,
    )
    decision = evaluate_pre_trade_risk(risk_config, risk_input)
    risk_event = make_risk_event(
        symbol=values.symbol,
        order_notional=float(order_notional),
        allowed=decision.allowed,
        reason=decision.reason,
        trace_id=trace_id,
    )

    if not decision.allowed:
        events = (risk_event,)
        if event_publisher is not None:
            event_publisher.publish_many(events)
        return ExecutionOutcome(
            accepted=False,
            reason=decision.reason,
            order_ack=None,
            emitted_events=events,
        )

    ack = adapter.submit_order(
        OrderRequest(
            symbol=values.symbol,
            side=values.side,
            quantity=values.quantity,
            price=values.price,
        )
    )
    lifecycle_event = make_order_lifecycle_event(
        order_id=ack.order_id,
        status=ack.status,
        exchange=exchange_name,
        symbol=values.symbol,
        trace_id=trace_id,
    )
    events = (risk_event, lifecycle_event)
    if event_publisher is not None:
        event_publisher.publish_many(events)

    return ExecutionOutcome(
        accepted=True,
        reason="submitted",
        order_ack=ack,
        emitted_events=events,
    )


def reconcile_order_status(
    adapter: ExchangeAdapter,
    order_id: str,
    symbol: str,
    exchange_name: str = "SIMULATED",
    trace_id: str | None = None,
    event_publisher: EventPublisher | None = None,
) -> ReconciliationOutcome:
    resolved_trace_id = trace_id or str(uuid.uuid4())
    ack = adapter.get_order_status(order_id)
    lifecycle_event = make_order_lifecycle_event(
        order_id=ack.order_id,
        status=ack.status,
        exchange=exchange_name,
        symbol=symbol,
        trace_id=resolved_trace_id,
    )
    events = (lifecycle_event,)
    if event_publisher is not None:
        event_publisher.publish_many(events)

    return ReconciliationOutcome(order_ack=ack, emitted_events=events)
