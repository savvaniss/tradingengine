from decimal import Decimal

from strategy_engine.risk import (
    PreTradeRiskConfig,
    PreTradeRiskInput,
    evaluate_pre_trade_risk,
)


def _config() -> PreTradeRiskConfig:
    return PreTradeRiskConfig(
        max_notional_per_order=Decimal("1000"),
        max_symbol_exposure=Decimal("5000"),
        max_leverage=Decimal("3"),
        max_slippage_bps=Decimal("50"),
    )


def test_risk_allows_safe_trade() -> None:
    decision = evaluate_pre_trade_risk(
        _config(),
        PreTradeRiskInput(
            order_notional=Decimal("500"),
            symbol_exposure_after_order=Decimal("1200"),
            leverage_after_order=Decimal("1.5"),
            slippage_bps=Decimal("10"),
        ),
    )

    assert decision.allowed
    assert decision.reason == "allowed"


def test_risk_blocks_exposure_breach() -> None:
    decision = evaluate_pre_trade_risk(
        _config(),
        PreTradeRiskInput(
            order_notional=Decimal("500"),
            symbol_exposure_after_order=Decimal("7000"),
            leverage_after_order=Decimal("1.5"),
            slippage_bps=Decimal("10"),
        ),
    )

    assert not decision.allowed
    assert decision.reason == "max_symbol_exposure_exceeded"
