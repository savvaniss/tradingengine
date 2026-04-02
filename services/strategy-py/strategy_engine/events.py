from __future__ import annotations

from datetime import datetime, timezone
import uuid
from typing import Any


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def make_risk_event(
    *,
    symbol: str,
    order_notional: float,
    allowed: bool,
    reason: str,
    trace_id: str,
) -> dict[str, Any]:
    return {
        "event_id": str(uuid.uuid4()),
        "event_type": "risk.pretrade.evaluated",
        "event_version": "v1",
        "occurred_at": _now_iso(),
        "trace_id": trace_id,
        "symbol": symbol,
        "order_notional": order_notional,
        "allowed": allowed,
        "reason": reason,
    }


def make_order_lifecycle_event(
    *,
    order_id: str,
    status: str,
    exchange: str,
    symbol: str,
    trace_id: str,
) -> dict[str, Any]:
    return {
        "event_id": str(uuid.uuid4()),
        "event_type": "execution.order.lifecycle",
        "event_version": "v1",
        "occurred_at": _now_iso(),
        "trace_id": trace_id,
        "order_id": order_id,
        "status": status,
        "exchange": exchange,
        "symbol": symbol,
        "filled_qty": 0,
        "remaining_qty": 0,
        "avg_fill_price": 0,
    }
