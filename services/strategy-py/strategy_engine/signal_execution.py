from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from .event_bus import EventPublisher
from .exchange import ExchangeAdapter
from .execution_pipeline import ExecutionInput, ExecutionOutcome, submit_with_risk_gate
from .risk import PreTradeRiskConfig


@dataclass(frozen=True)
class SignalExecutionConfig:
    default_order_quantity: Decimal = Decimal("0.01")
    default_slippage_bps: Decimal = Decimal("10")
    default_leverage_after_order: Decimal = Decimal("1")


def execute_signals(
    signals: tuple[dict[str, Any], ...],
    adapter: ExchangeAdapter,
    risk_config: PreTradeRiskConfig,
    exchange_name: str = "SIMULATED",
    event_publisher: EventPublisher | None = None,
    config: SignalExecutionConfig = SignalExecutionConfig(),
) -> tuple[ExecutionOutcome, ...]:
    out: list[ExecutionOutcome] = []
    for signal in signals:
        side = signal.get("side")
        symbol = signal.get("symbol")
        features = signal.get("features", {})

        if side not in {"BUY", "SELL"}:
            continue
        if not isinstance(symbol, str) or not symbol:
            continue

        price_raw = None
        if isinstance(features, dict):
            price_raw = features.get("price")
        if not isinstance(price_raw, (int, float)):
            continue

        price = Decimal(str(price_raw))
        quantity = config.default_order_quantity
        symbol_exposure_after_order = price * quantity

        outcome = submit_with_risk_gate(
            adapter=adapter,
            risk_config=risk_config,
            values=ExecutionInput(
                symbol=symbol,
                side=side,
                quantity=quantity,
                price=price,
                symbol_exposure_after_order=symbol_exposure_after_order,
                leverage_after_order=config.default_leverage_after_order,
                slippage_bps=config.default_slippage_bps,
            ),
            exchange_name=exchange_name,
            event_publisher=event_publisher,
        )
        out.append(outcome)

    return tuple(out)