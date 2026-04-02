from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from strategy_engine.event_bus import NdjsonFileEventPublisher
from strategy_engine.event_store import load_ndjson_events
from strategy_engine.exchange import InMemoryExchangeSimulator, OrderAck, OrderRequest
from strategy_engine.execution_pipeline import ExecutionInput
from strategy_engine.execution_runtime import ExecutionRuntime
from strategy_engine.risk import PreTradeRiskConfig
from strategy_engine.schema_runtime import RuntimeEventValidator


def _risk_config() -> PreTradeRiskConfig:
    return PreTradeRiskConfig(
        max_notional_per_order=Decimal("1000"),
        max_symbol_exposure=Decimal("5000"),
        max_leverage=Decimal("3"),
        max_slippage_bps=Decimal("50"),
    )


def test_execution_runtime_submit_then_reconcile_terminal_transition(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    validator = RuntimeEventValidator(root)
    publisher = NdjsonFileEventPublisher(tmp_path / "events.ndjson", validator=validator)

    sim = InMemoryExchangeSimulator()
    runtime = ExecutionRuntime(
        adapter=sim,
        risk_config=_risk_config(),
        event_publisher=publisher,
        exchange_name="SIMULATED",
    )

    submitted = runtime.submit(
        ExecutionInput(
            symbol="BTCUSDT",
            side="BUY",
            quantity=Decimal("0.01"),
            price=Decimal("50000"),
            symbol_exposure_after_order=Decimal("1000"),
            leverage_after_order=Decimal("1.2"),
            slippage_bps=Decimal("10"),
        )
    )
    assert submitted.accepted
    assert submitted.order_ack is not None
    assert len(runtime.worker.tracked_order_ids()) == 1

    sim.cancel_order(submitted.order_ack.order_id)
    summary = runtime.reconcile_until_stable(max_cycles=2)
    assert summary.total_emitted == 1
    assert summary.remaining_open_count == 0

    stored = load_ndjson_events(tmp_path / "events.ndjson")
    assert len(stored) == 3
    assert stored[0].event_type == "risk.pretrade.evaluated"
    assert stored[1].event_type == "execution.order.lifecycle"
    assert stored[2].event_type == "execution.order.lifecycle"
    assert stored[2].payload["status"] == "CANCELED"


@dataclass
class _TerminalOnSubmitAdapter:
    def submit_order(self, request: OrderRequest) -> OrderAck:
        return OrderAck(order_id="t-1", status="FILLED")

    def cancel_order(self, order_id: str) -> OrderAck:
        return OrderAck(order_id=order_id, status="CANCELED")

    def get_order_status(self, order_id: str) -> OrderAck:
        return OrderAck(order_id=order_id, status="FILLED")


def test_execution_runtime_does_not_track_terminal_submit_status(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    validator = RuntimeEventValidator(root)
    publisher = NdjsonFileEventPublisher(tmp_path / "events.ndjson", validator=validator)

    runtime = ExecutionRuntime(
        adapter=_TerminalOnSubmitAdapter(),
        risk_config=_risk_config(),
        event_publisher=publisher,
        exchange_name="SIMULATED",
    )

    submitted = runtime.submit(
        ExecutionInput(
            symbol="BTCUSDT",
            side="BUY",
            quantity=Decimal("0.01"),
            price=Decimal("50000"),
            symbol_exposure_after_order=Decimal("1000"),
            leverage_after_order=Decimal("1.2"),
            slippage_bps=Decimal("10"),
        )
    )

    assert submitted.accepted
    assert submitted.order_ack is not None
    assert submitted.order_ack.status == "FILLED"
    assert runtime.worker.tracked_order_ids() == ()