from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class PreTradeRiskConfig:
    max_notional_per_order: Decimal
    max_symbol_exposure: Decimal
    max_leverage: Decimal
    max_slippage_bps: Decimal


@dataclass(frozen=True)
class PreTradeRiskInput:
    order_notional: Decimal
    symbol_exposure_after_order: Decimal
    leverage_after_order: Decimal
    slippage_bps: Decimal


@dataclass(frozen=True)
class PreTradeRiskDecision:
    allowed: bool
    reason: str


def evaluate_pre_trade_risk(config: PreTradeRiskConfig, values: PreTradeRiskInput) -> PreTradeRiskDecision:
    if values.order_notional > config.max_notional_per_order:
        return PreTradeRiskDecision(False, "max_notional_per_order_exceeded")
    if values.symbol_exposure_after_order > config.max_symbol_exposure:
        return PreTradeRiskDecision(False, "max_symbol_exposure_exceeded")
    if values.leverage_after_order > config.max_leverage:
        return PreTradeRiskDecision(False, "max_leverage_exceeded")
    if values.slippage_bps > config.max_slippage_bps:
        return PreTradeRiskDecision(False, "max_slippage_exceeded")
    return PreTradeRiskDecision(True, "allowed")
