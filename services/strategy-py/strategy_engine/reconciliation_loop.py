from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Callable

from .reconciliation_worker import ReconcileBatchOutcome


@dataclass(frozen=True)
class ReconciliationLoopSummary:
    cycles: int
    total_polled: int
    total_emitted: int
    last_remaining_open_count: int
    stopped_by_signal: bool


def run_reconciliation_loop(
    reconcile_once: Callable[[], ReconcileBatchOutcome],
    interval_seconds: float,
    max_cycles: int | None = None,
    stop_requested: Callable[[], bool] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> ReconciliationLoopSummary:
    if interval_seconds < 0:
        raise ValueError("interval_seconds must be non-negative")
    if max_cycles is not None and max_cycles < 1:
        raise ValueError("max_cycles must be >= 1")

    total_polled = 0
    total_emitted = 0
    cycles = 0
    last_remaining = 0
    stopped_by_signal = False

    while True:
        if stop_requested is not None and stop_requested():
            stopped_by_signal = True
            break

        out = reconcile_once()
        cycles += 1
        total_polled += out.polled_count
        total_emitted += out.emitted_count
        last_remaining = out.remaining_open_count

        if max_cycles is not None and cycles >= max_cycles:
            break

        if stop_requested is not None and stop_requested():
            stopped_by_signal = True
            break

        sleep_fn(interval_seconds)

    return ReconciliationLoopSummary(
        cycles=cycles,
        total_polled=total_polled,
        total_emitted=total_emitted,
        last_remaining_open_count=last_remaining,
        stopped_by_signal=stopped_by_signal,
    )