from __future__ import annotations

import json
from pathlib import Path

from .reconciliation_worker import OrderReconciliationWorker, TrackedOrder


def save_worker_state(path: Path, worker: OrderReconciliationWorker) -> None:
    payload = {
        "version": "v1",
        "tracked_orders": [
            {
                "order_id": item.order_id,
                "symbol": item.symbol,
                "last_status": item.last_status,
            }
            for item in worker.tracked_orders_snapshot()
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, sort_keys=True, indent=2), encoding="utf-8")


def load_worker_state(path: Path, worker: OrderReconciliationWorker) -> int:
    if not path.exists():
        return 0

    payload = json.loads(path.read_text(encoding="utf-8"))
    tracked_raw = payload.get("tracked_orders", [])
    if not isinstance(tracked_raw, list):
        raise ValueError("tracked_orders must be a list")

    tracked: list[TrackedOrder] = []
    for entry in tracked_raw:
        if not isinstance(entry, dict):
            raise ValueError("tracked_orders entries must be objects")
        order_id = entry.get("order_id")
        symbol = entry.get("symbol")
        last_status = entry.get("last_status")
        if not isinstance(order_id, str) or not isinstance(symbol, str) or not isinstance(last_status, str):
            raise ValueError("tracked order requires string order_id/symbol/last_status")
        tracked.append(TrackedOrder(order_id=order_id, symbol=symbol, last_status=last_status))

    worker.load_tracked_orders(tuple(tracked))
    return len(tracked)