from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .replay import ReplayConfig, run_replay


@dataclass(frozen=True)
class BacktestResult:
    final_cash: float
    trades_executed: int
    result_hash: str


def run_backtest(events: list[dict], initial_cash: float) -> BacktestResult:
    """Deterministic backtesting wrapper over replay engine.

    Backtesting is implemented via the replay runtime so historical and recorded-session
    execution paths share the same deterministic core.
    """
    replay_result = run_replay(
        events,
        ReplayConfig(
            initial_cash=Decimal(str(initial_cash)),
            fee_bps=Decimal("0"),
            slippage_bps=Decimal("0"),
        ),
    )
    return BacktestResult(
        final_cash=float(replay_result.final_cash),
        trades_executed=replay_result.trades_executed,
        result_hash=replay_result.result_hash,
    )
