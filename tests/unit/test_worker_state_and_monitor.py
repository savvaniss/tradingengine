from __future__ import annotations

import json
from pathlib import Path
from urllib import request as urllib_request

from strategy_engine.reconciliation_worker import OrderReconciliationWorker
from strategy_engine.worker_monitor import WorkerMetrics, start_worker_http_server
from strategy_engine.worker_state import load_worker_state, save_worker_state


def test_worker_state_roundtrip(tmp_path: Path) -> None:
    worker = OrderReconciliationWorker()
    worker.track("o-1", symbol="BTCUSDT", initial_status="ACKNOWLEDGED")
    worker.track("o-2", symbol="ETHUSDT", initial_status="PARTIALLY_FILLED")

    path = tmp_path / "state.json"
    save_worker_state(path, worker)

    restored = OrderReconciliationWorker()
    loaded = load_worker_state(path, restored)

    assert loaded == 2
    assert restored.tracked_order_ids() == ("o-1", "o-2")


def test_worker_state_rejects_bad_payload(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"tracked_orders": ["bad"]}), encoding="utf-8")

    worker = OrderReconciliationWorker()
    try:
        load_worker_state(path, worker)
        assert False, "expected ValueError"
    except ValueError as exc:
        assert "entries" in str(exc)


def test_worker_monitor_http_endpoints() -> None:
    metrics = WorkerMetrics(cycles=2, total_polled=5, total_emitted=1, remaining_open_count=3)
    server = start_worker_http_server(port=0, metrics=metrics, is_running=lambda: True)

    host, port = server.server.server_address
    with urllib_request.urlopen(f"http://{host}:{port}/health", timeout=2) as response:  # nosec B310
        body = json.loads(response.read().decode("utf-8"))
        assert body["status"] == "ok"
        assert body["cycles"] == 2

    with urllib_request.urlopen(f"http://{host}:{port}/metrics", timeout=2) as response:  # nosec B310
        text = response.read().decode("utf-8")
        assert "trading_reconcile_cycles_total 2" in text
        assert "trading_reconcile_open_orders 3" in text

    server.stop()