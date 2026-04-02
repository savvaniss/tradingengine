from decimal import Decimal

from strategy_engine.replay import ReplayConfig, run_replay


def test_replay_is_deterministic() -> None:
    events = [
        {"timestamp": 3, "price": 103.0},
        {"timestamp": 1, "price": 100.0},
        {"timestamp": 2, "price": 101.0},
    ]
    config = ReplayConfig(initial_cash=Decimal("100"), fee_bps=Decimal("1"), slippage_bps=Decimal("1"))

    left = run_replay(events, config)
    right = run_replay(events, config)

    assert left == right


def test_replay_applies_fees_and_slippage() -> None:
    events = [
        {"timestamp": 1, "price": 100.0},
        {"timestamp": 2, "price": 101.0},
    ]

    result = run_replay(
        events,
        ReplayConfig(initial_cash=Decimal("100"), fee_bps=Decimal("10"), slippage_bps=Decimal("10")),
    )

    assert result.final_cash < Decimal("100")
    assert result.trades_executed == 2
    assert len(result.result_hash) == 64
