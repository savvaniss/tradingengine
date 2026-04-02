from __future__ import annotations

from strategy_engine.reconciliation_loop import run_reconciliation_loop
from strategy_engine.reconciliation_worker import ReconcileBatchOutcome


def test_reconciliation_loop_stops_at_max_cycles_and_accumulates() -> None:
    outcomes = [
        ReconcileBatchOutcome(polled_count=2, emitted_count=1, remaining_open_count=2, emitted_events=()),
        ReconcileBatchOutcome(polled_count=2, emitted_count=0, remaining_open_count=2, emitted_events=()),
        ReconcileBatchOutcome(polled_count=2, emitted_count=1, remaining_open_count=1, emitted_events=()),
    ]
    state = {"idx": 0}
    sleeps: list[float] = []

    def reconcile_once() -> ReconcileBatchOutcome:
        out = outcomes[state["idx"]]
        state["idx"] += 1
        return out

    summary = run_reconciliation_loop(
        reconcile_once=reconcile_once,
        interval_seconds=0.25,
        max_cycles=3,
        sleep_fn=sleeps.append,
    )

    assert summary.cycles == 3
    assert summary.total_polled == 6
    assert summary.total_emitted == 2
    assert summary.last_remaining_open_count == 1
    assert summary.stopped_by_signal is False
    assert sleeps == [0.25, 0.25]


def test_reconciliation_loop_stops_before_first_cycle_when_requested() -> None:
    summary = run_reconciliation_loop(
        reconcile_once=lambda: ReconcileBatchOutcome(1, 1, 0, ()),
        interval_seconds=0,
        stop_requested=lambda: True,
        max_cycles=3,
    )
    assert summary.cycles == 0
    assert summary.total_polled == 0
    assert summary.total_emitted == 0
    assert summary.stopped_by_signal is True


def test_reconciliation_loop_rejects_invalid_arguments() -> None:
    try:
        run_reconciliation_loop(
            reconcile_once=lambda: ReconcileBatchOutcome(0, 0, 0, ()),
            interval_seconds=-1,
        )
        assert False, "expected ValueError"
    except ValueError as exc:
        assert "interval_seconds" in str(exc)