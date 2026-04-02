from __future__ import annotations

from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
from typing import Callable

from .reconciliation_worker import ReconcileBatchOutcome


@dataclass
class WorkerMetrics:
    cycles: int = 0
    total_polled: int = 0
    total_emitted: int = 0
    remaining_open_count: int = 0

    def update(self, out: ReconcileBatchOutcome) -> None:
        self.cycles += 1
        self.total_polled += out.polled_count
        self.total_emitted += out.emitted_count
        self.remaining_open_count = out.remaining_open_count

    def as_health(self, running: bool) -> dict[str, object]:
        return {
            "status": "ok" if running else "stopping",
            "cycles": self.cycles,
            "tracked_open_orders": self.remaining_open_count,
        }

    def as_prometheus(self) -> str:
        return "\n".join(
            [
                "# TYPE trading_reconcile_cycles_total counter",
                f"trading_reconcile_cycles_total {self.cycles}",
                "# TYPE trading_reconcile_polled_total counter",
                f"trading_reconcile_polled_total {self.total_polled}",
                "# TYPE trading_reconcile_emitted_total counter",
                f"trading_reconcile_emitted_total {self.total_emitted}",
                "# TYPE trading_reconcile_open_orders gauge",
                f"trading_reconcile_open_orders {self.remaining_open_count}",
                "",
            ]
        )


@dataclass
class WorkerHttpServer:
    server: ThreadingHTTPServer
    thread: threading.Thread

    def stop(self) -> None:
        self.server.shutdown()
        self.thread.join(timeout=5)


def start_worker_http_server(
    port: int,
    metrics: WorkerMetrics,
    is_running: Callable[[], bool],
    host: str = "127.0.0.1",
) -> WorkerHttpServer:
    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/health":
                body = json.dumps(metrics.as_health(running=is_running())).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if self.path == "/metrics":
                body = metrics.as_prometheus().encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; version=0.0.4")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            self.send_response(404)
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:  # noqa: A003
            return

    server = ThreadingHTTPServer((host, port), _Handler)
    thread = threading.Thread(target=server.serve_forever, name="worker-http", daemon=True)
    thread.start()
    return WorkerHttpServer(server=server, thread=thread)