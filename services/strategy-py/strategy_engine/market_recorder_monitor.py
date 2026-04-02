from __future__ import annotations

from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
from typing import Callable


@dataclass
class RecorderMetrics:
    cycles: int = 0
    total_written: int = 0
    last_points_written: int = 0
    last_cursor_ms: int = 0
    last_write_epoch_s: float = 0.0
    error_count: int = 0
    pruned_files_total: int = 0
    compacted_runs_total: int = 0
    dropped_points_total: int = 0

    def update_success(self, points_written: int, next_start_ms: int, now_epoch_s: float) -> None:
        self.cycles += 1
        self.total_written += max(0, points_written)
        self.last_points_written = max(0, points_written)
        self.last_cursor_ms = max(0, int(next_start_ms))
        if points_written > 0:
            self.last_write_epoch_s = max(0.0, float(now_epoch_s))

    def update_error(self) -> None:
        self.error_count += 1

    def update_maintenance(self, *, pruned_files: int = 0, compacted_runs: int = 0, dropped_points: int = 0) -> None:
        self.pruned_files_total += max(0, pruned_files)
        self.compacted_runs_total += max(0, compacted_runs)
        self.dropped_points_total += max(0, dropped_points)

    def as_health(
        self,
        *,
        running: bool,
        now_epoch_s: float,
        stale_threshold_seconds: float,
    ) -> dict[str, object]:
        if not running:
            status = "stopping"
            stale = False
        else:
            stale = False
            if self.last_write_epoch_s > 0 and stale_threshold_seconds > 0:
                stale = (now_epoch_s - self.last_write_epoch_s) > stale_threshold_seconds
            status = "degraded" if stale else "ok"

        return {
            "status": status,
            "stale": stale,
            "cycles": self.cycles,
            "total_written": self.total_written,
            "last_points_written": self.last_points_written,
            "last_cursor_ms": self.last_cursor_ms,
            "error_count": self.error_count,
            "pruned_files_total": self.pruned_files_total,
            "compacted_runs_total": self.compacted_runs_total,
            "dropped_points_total": self.dropped_points_total,
        }

    def as_prometheus(self, *, now_epoch_s: float, stale_threshold_seconds: float) -> str:
        stale = 0
        if self.last_write_epoch_s > 0 and stale_threshold_seconds > 0:
            stale = 1 if (now_epoch_s - self.last_write_epoch_s) > stale_threshold_seconds else 0

        return "\n".join(
            [
                "# TYPE trading_market_recorder_cycles_total counter",
                f"trading_market_recorder_cycles_total {self.cycles}",
                "# TYPE trading_market_recorder_points_total counter",
                f"trading_market_recorder_points_total {self.total_written}",
                "# TYPE trading_market_recorder_last_points_written gauge",
                f"trading_market_recorder_last_points_written {self.last_points_written}",
                "# TYPE trading_market_recorder_last_cursor_ms gauge",
                f"trading_market_recorder_last_cursor_ms {self.last_cursor_ms}",
                "# TYPE trading_market_recorder_error_total counter",
                f"trading_market_recorder_error_total {self.error_count}",
                "# TYPE trading_market_recorder_pruned_files_total counter",
                f"trading_market_recorder_pruned_files_total {self.pruned_files_total}",
                "# TYPE trading_market_recorder_compacted_runs_total counter",
                f"trading_market_recorder_compacted_runs_total {self.compacted_runs_total}",
                "# TYPE trading_market_recorder_dropped_points_total counter",
                f"trading_market_recorder_dropped_points_total {self.dropped_points_total}",
                "# TYPE trading_market_recorder_stale gauge",
                f"trading_market_recorder_stale {stale}",
                "",
            ]
        )


@dataclass
class RecorderHttpServer:
    server: ThreadingHTTPServer
    thread: threading.Thread

    def stop(self) -> None:
        self.server.shutdown()
        self.thread.join(timeout=5)


def start_recorder_http_server(
    *,
    port: int,
    metrics: RecorderMetrics,
    is_running: Callable[[], bool],
    now_epoch_s: Callable[[], float],
    stale_threshold_seconds: float,
    host: str = "127.0.0.1",
) -> RecorderHttpServer:
    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/health":
                body = json.dumps(
                    metrics.as_health(
                        running=is_running(),
                        now_epoch_s=now_epoch_s(),
                        stale_threshold_seconds=stale_threshold_seconds,
                    )
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if self.path == "/metrics":
                body = metrics.as_prometheus(
                    now_epoch_s=now_epoch_s(),
                    stale_threshold_seconds=stale_threshold_seconds,
                ).encode("utf-8")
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
    thread = threading.Thread(target=server.serve_forever, name="market-recorder-http", daemon=True)
    thread.start()
    return RecorderHttpServer(server=server, thread=thread)