from decimal import Decimal
from pathlib import Path

from strategy_engine.event_bus import NdjsonFileEventPublisher
from strategy_engine.event_store import load_ndjson_events
from strategy_engine.execution_pipeline import ExecutionInput, submit_with_risk_gate
from strategy_engine.exchange import InMemoryExchangeSimulator
from strategy_engine.replay import ReplayConfig, run_replay
from strategy_engine.risk import PreTradeRiskConfig
from strategy_engine.schema_runtime import RuntimeEventValidator


def test_replay_to_execution_flow(tmp_path: Path) -> None:
    events = [
        {"timestamp": 1, "price": 100.0},
        {"timestamp": 2, "price": 101.0},
        {"timestamp": 3, "price": 102.0},
    ]

    replay_result = run_replay(
        events,
        ReplayConfig(
            initial_cash=Decimal("1000"),
            fee_bps=Decimal("0"),
            slippage_bps=Decimal("0"),
        ),
    )

    assert replay_result.trades_executed == 3

    risk_config = PreTradeRiskConfig(
        max_notional_per_order=Decimal("1000"),
        max_symbol_exposure=Decimal("5000"),
        max_leverage=Decimal("3"),
        max_slippage_bps=Decimal("50"),
    )

    event_path = tmp_path / "events.ndjson"
    root = Path(__file__).resolve().parents[2]
    validator = RuntimeEventValidator(root)
    publisher = NdjsonFileEventPublisher(event_path, validator=validator)

    out = submit_with_risk_gate(
        InMemoryExchangeSimulator(),
        risk_config,
        ExecutionInput(
            symbol="BTCUSDT",
            side="BUY",
            quantity=Decimal("0.01"),
            price=Decimal("50000"),
            symbol_exposure_after_order=Decimal("1000"),
            leverage_after_order=Decimal("1.5"),
            slippage_bps=Decimal("10"),
        ),
        exchange_name="SIMULATED",
        event_publisher=publisher,
    )

    assert out.accepted
    assert out.order_ack is not None
    assert any(e["event_type"] == "risk.pretrade.evaluated" for e in out.emitted_events)
    assert any(e["event_type"] == "execution.order.lifecycle" for e in out.emitted_events)

    stored = load_ndjson_events(event_path)
    assert len(stored) == 2
    assert stored[0].event_type == "risk.pretrade.evaluated"
    assert stored[1].event_type == "execution.order.lifecycle"
