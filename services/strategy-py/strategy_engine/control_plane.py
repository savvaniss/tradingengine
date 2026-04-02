from __future__ import annotations

from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from datetime import datetime, timezone
import json
import re
import threading
import uuid
from urllib.parse import parse_qs, urlsplit
from typing import Callable

from .event_bus import EventPublisher


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


@dataclass
class ControlPlaneState:
    emergency_stop_active: bool = False
    paused_strategies: set[str] = field(default_factory=set)
    state_file: Path | None = None
    event_publisher: EventPublisher | None = None
    on_pause: Callable[[str], None] | None = None
    on_resume: Callable[[str], None] | None = None
    on_emergency_stop: Callable[[], None] | None = None
    telemetry_provider: Callable[[], dict[str, object]] | None = None
    telemetry_history_provider: Callable[[int], list[dict[str, object]]] | None = None
    telemetry_analytics_provider: Callable[[int], dict[str, object]] | None = None
    recorded_backtest_runner: Callable[[str, int, int, float], dict[str, object]] | None = None

    @staticmethod
    def load(path: Path, event_publisher: EventPublisher | None = None) -> "ControlPlaneState":
        if not path.exists():
            return ControlPlaneState(state_file=path, event_publisher=event_publisher)

        payload = json.loads(path.read_text(encoding="utf-8"))
        paused = payload.get("paused_strategies", [])
        emergency = bool(payload.get("emergency_stop_active", False))
        if not isinstance(paused, list):
            raise ValueError("paused_strategies must be a list")

        return ControlPlaneState(
            emergency_stop_active=emergency,
            paused_strategies={str(item) for item in paused},
            state_file=path,
            event_publisher=event_publisher,
        )

    def save(self) -> None:
        if self.state_file is None:
            return
        payload = {
            "emergency_stop_active": self.emergency_stop_active,
            "paused_strategies": sorted(self.paused_strategies),
        }
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")

    def _emit(self, event: dict[str, object]) -> None:
        if self.event_publisher is not None:
            self.event_publisher.publish(event)

    def health_payload(self) -> dict[str, object]:
        return {
            "status": "ok",
            "emergency_stop_active": self.emergency_stop_active,
            "paused_strategies": sorted(self.paused_strategies),
        }

    def strategies_payload(self) -> dict[str, object]:
        return {
            "strategies": [
                {
                    "strategy_id": strategy_id,
                    "state": "paused",
                }
                for strategy_id in sorted(self.paused_strategies)
            ],
            "emergency_stop_active": self.emergency_stop_active,
        }

    def pause_strategy(self, strategy_id: str) -> dict[str, object]:
        self.paused_strategies.add(strategy_id)
        if self.on_pause is not None:
            self.on_pause(strategy_id)
        self.save()
        self._emit(
            {
                "event_id": str(uuid.uuid4()),
                "event_type": "controlplane.strategy.state.changed",
                "event_version": "v1",
                "occurred_at": _now_iso(),
                "strategy_id": strategy_id,
                "action": "pause",
                "state": "paused",
                "emergency_stop_active": self.emergency_stop_active,
            }
        )
        return {
            "accepted": True,
            "strategy_id": strategy_id,
            "state": "paused",
            "emergency_stop_active": self.emergency_stop_active,
        }

    def resume_strategy(self, strategy_id: str) -> dict[str, object]:
        if self.emergency_stop_active:
            self._emit(
                {
                    "event_id": str(uuid.uuid4()),
                    "event_type": "controlplane.strategy.state.changed",
                    "event_version": "v1",
                    "occurred_at": _now_iso(),
                    "strategy_id": strategy_id,
                    "action": "resume",
                    "state": "blocked",
                    "emergency_stop_active": True,
                    "reason": "emergency_stop_active",
                }
            )
            return {
                "accepted": False,
                "strategy_id": strategy_id,
                "state": "blocked",
                "reason": "emergency_stop_active",
            }

        self.paused_strategies.discard(strategy_id)
        if self.on_resume is not None:
            self.on_resume(strategy_id)
        self.save()
        self._emit(
            {
                "event_id": str(uuid.uuid4()),
                "event_type": "controlplane.strategy.state.changed",
                "event_version": "v1",
                "occurred_at": _now_iso(),
                "strategy_id": strategy_id,
                "action": "resume",
                "state": "running",
                "emergency_stop_active": False,
            }
        )
        return {
            "accepted": True,
            "strategy_id": strategy_id,
            "state": "running",
        }

    def emergency_stop(self) -> dict[str, object]:
        self.emergency_stop_active = True
        if self.on_emergency_stop is not None:
            self.on_emergency_stop()
        self.save()
        self._emit(
            {
                "event_id": str(uuid.uuid4()),
                "event_type": "controlplane.system.emergency_stop",
                "event_version": "v1",
                "occurred_at": _now_iso(),
                "state": "emergency_stop_active",
            }
        )
        return {
            "accepted": True,
            "state": "emergency_stop_active",
        }


@dataclass
class ControlPlaneServer:
    server: ThreadingHTTPServer
    thread: threading.Thread

    def stop(self) -> None:
        self.server.shutdown()
        self.thread.join(timeout=5)


def _build_handler(state: ControlPlaneState) -> type[BaseHTTPRequestHandler]:
    class _Handler(BaseHTTPRequestHandler):
        def _cors_headers(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")

        def _respond(self, status: int, payload: dict[str, object]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self._cors_headers()
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(204)
            self._cors_headers()
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlsplit(self.path)
            path = parsed.path
            query = parse_qs(parsed.query)

            if path == "/health":
                self._respond(200, state.health_payload())
                return
            if path == "/strategies":
                self._respond(200, state.strategies_payload())
                return
            if path == "/telemetry":
                payload = state.telemetry_provider() if state.telemetry_provider is not None else {}
                self._respond(200, payload)
                return
            if path == "/telemetry/history":
                limit = _query_limit(query)
                payload = (
                    state.telemetry_history_provider(limit)
                    if state.telemetry_history_provider is not None
                    else []
                )
                self._respond(200, {"items": payload})
                return
            if path == "/telemetry/analytics":
                limit = _query_limit(query)
                payload = (
                    state.telemetry_analytics_provider(limit)
                    if state.telemetry_analytics_provider is not None
                    else {
                        "points": 0,
                        "return_pct": 0.0,
                        "max_drawdown_pct": 0.0,
                        "duration_seconds": 0.0,
                    }
                )
                self._respond(200, payload)
                return
            if path == "/backtests/recorded":
                if state.recorded_backtest_runner is None:
                    self._respond(503, {"error": "backtest_runner_unavailable"})
                    return
                try:
                    symbol = _query_required_str(query, "symbol")
                    start_ms = _query_required_int(query, "start_ms")
                    end_ms = _query_required_int(query, "end_ms")
                    initial_cash = _query_required_float(query, "initial_cash")
                    payload = state.recorded_backtest_runner(symbol, start_ms, end_ms, initial_cash)
                    self._respond(200, payload)
                    return
                except ValueError as exc:
                    self._respond(400, {"error": "bad_request", "detail": str(exc)})
                    return
            self._respond(404, {"error": "not_found"})

        def do_POST(self) -> None:  # noqa: N802
            pause_match = re.fullmatch(r"/strategies/([^/]+)/pause", self.path)
            if pause_match is not None:
                self._respond(202, state.pause_strategy(pause_match.group(1)))
                return

            resume_match = re.fullmatch(r"/strategies/([^/]+)/resume", self.path)
            if resume_match is not None:
                self._respond(202, state.resume_strategy(resume_match.group(1)))
                return

            if self.path == "/system/emergency-stop":
                self._respond(202, state.emergency_stop())
                return

            self._respond(404, {"error": "not_found"})

        def log_message(self, format: str, *args: object) -> None:  # noqa: A003
            return

    return _Handler


def start_control_plane_server(
    state: ControlPlaneState,
    host: str = "127.0.0.1",
    port: int = 8081,
) -> ControlPlaneServer:
    server = ThreadingHTTPServer((host, port), _build_handler(state))
    thread = threading.Thread(target=server.serve_forever, name="control-plane", daemon=True)
    thread.start()
    return ControlPlaneServer(server=server, thread=thread)


def _query_limit(query: dict[str, list[str]]) -> int:
    values = query.get("limit")
    if not values:
        return 200
    raw = values[0]
    try:
        parsed = int(raw)
    except ValueError:
        return 200
    return min(max(parsed, 1), 10000)


def _query_required_str(query: dict[str, list[str]], key: str) -> str:
    values = query.get(key)
    if not values or not values[0].strip():
        raise ValueError(f"missing required query parameter: {key}")
    return values[0].strip()


def _query_required_int(query: dict[str, list[str]], key: str) -> int:
    raw = _query_required_str(query, key)
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"invalid integer query parameter: {key}") from exc


def _query_required_float(query: dict[str, list[str]], key: str) -> float:
    raw = _query_required_str(query, key)
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(f"invalid float query parameter: {key}") from exc