from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Callable

from .recorded_market_data import RecordedMarketDataStore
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


def run_backtest_from_recorded_data(
    *,
    data_root: Path,
    symbol: str,
    start_ms: int,
    end_ms: int,
    initial_cash: float,
) -> BacktestResult:
    store = RecordedMarketDataStore(data_root)
    events = store.load_range(symbol=symbol, start_ms=start_ms, end_ms=end_ms)
    return run_backtest(events, initial_cash=initial_cash)


def run_backtest_from_recorded_data_with_progress(
    *,
    data_root: Path,
    symbol: str,
    start_ms: int,
    end_ms: int,
    initial_cash: float,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> BacktestResult:
    store = RecordedMarketDataStore(data_root)
    events = store.load_range(symbol=symbol, start_ms=start_ms, end_ms=end_ms)

    replay_result = run_replay(
        events,
        ReplayConfig(
            initial_cash=Decimal(str(initial_cash)),
            fee_bps=Decimal("0"),
            slippage_bps=Decimal("0"),
        ),
        progress_callback=progress_callback,
    )
    return BacktestResult(
        final_cash=float(replay_result.final_cash),
        trades_executed=replay_result.trades_executed,
        result_hash=replay_result.result_hash,
    )
