from pathlib import Path

import pytest

from strategy_engine.schema_runtime import RuntimeEventValidator, RuntimeSchemaError


def _validator() -> RuntimeEventValidator:
    root = Path(__file__).resolve().parents[2]
    return RuntimeEventValidator(root)


def test_runtime_validator_accepts_valid_execution_event() -> None:
    validator = _validator()
    event = {
        "event_id": "1",
        "event_type": "execution.order.lifecycle",
        "event_version": "v1",
        "occurred_at": "2026-01-01T00:00:00+00:00",
        "trace_id": "t1",
        "order_id": "o1",
        "status": "ACKNOWLEDGED",
        "exchange": "SIM",
        "symbol": "BTCUSDT",
        "filled_qty": 0,
        "remaining_qty": 0,
        "avg_fill_price": 0,
    }

    validator.validate(event)


def test_runtime_validator_rejects_missing_fields() -> None:
    validator = _validator()
    bad = {
        "event_type": "risk.pretrade.evaluated",
        "event_version": "v1",
    }

    with pytest.raises(RuntimeSchemaError):
        validator.validate(bad)
