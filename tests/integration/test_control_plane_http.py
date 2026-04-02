from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Any
from urllib import request as urllib_request
from urllib.error import HTTPError

from strategy_engine.control_plane import AuthManager, BacktestJobManager, ControlPlaneState, start_control_plane_server


def _json_get(url: str) -> tuple[int, dict]:
    with urllib_request.urlopen(url, timeout=2) as response:  # nosec B310
        return response.status, json.loads(response.read().decode("utf-8"))


def _text_get(url: str) -> tuple[int, str]:
    with urllib_request.urlopen(url, timeout=2) as response:  # nosec B310
        return response.status, response.read().decode("utf-8")


def _json_post(url: str) -> tuple[int, dict]:
    req = urllib_request.Request(url=url, method="POST")
    with urllib_request.urlopen(req, timeout=2) as response:  # nosec B310
        return response.status, json.loads(response.read().decode("utf-8"))


def _json_post_with_body(url: str, payload: dict) -> tuple[int, dict]:
    req = urllib_request.Request(
        url=url,
        method="POST",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib_request.urlopen(req, timeout=2) as response:  # nosec B310
        return response.status, json.loads(response.read().decode("utf-8"))


def _json_post_with_headers(url: str, payload: dict, headers: dict[str, str]) -> tuple[int, dict]:
    req = urllib_request.Request(
        url=url,
        method="POST",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
    )
    with urllib_request.urlopen(req, timeout=2) as response:  # nosec B310
        return response.status, json.loads(response.read().decode("utf-8"))


def _json_get_with_headers(url: str, headers: dict[str, str]) -> tuple[int, dict]:
    req = urllib_request.Request(url=url, method="GET", headers=headers)
    with urllib_request.urlopen(req, timeout=2) as response:  # nosec B310
        return response.status, json.loads(response.read().decode("utf-8"))


def _options(url: str) -> int:
    req = urllib_request.Request(url=url, method="OPTIONS")
    with urllib_request.urlopen(req, timeout=2) as response:  # nosec B310
        return response.status


def _base_url(server: Any) -> str:
    address = server.server.server_address
    host = address[0]
    port = address[1]
    return f"http://{host}:{port}"


def test_control_plane_http_endpoints_roundtrip() -> None:
    state = ControlPlaneState()
    server = start_control_plane_server(state, host="127.0.0.1", port=0)
    base = _base_url(server)

    try:
        code, health = _json_get(f"{base}/health")
        assert code == 200
        assert health["status"] == "ok"

        code, telemetry = _json_get(f"{base}/telemetry")
        assert code == 200
        assert isinstance(telemetry, dict)

        code, paused = _json_post(f"{base}/strategies/alpha/pause")
        assert code == 202
        assert paused["accepted"] is True

        code, strategies = _json_get(f"{base}/strategies")
        assert code == 200
        assert len(strategies["strategies"]) == 1
        assert strategies["strategies"][0]["strategy_id"] == "alpha"

        code, stopped = _json_post(f"{base}/system/emergency-stop")
        assert code == 202
        assert stopped["state"] == "emergency_stop_active"

        code, resumed = _json_post(f"{base}/strategies/alpha/resume")
        assert code == 202
        assert resumed["accepted"] is False

        code = _options(f"{base}/strategies/alpha/pause")
        assert code == 204
    finally:
        server.stop()


def test_control_plane_http_not_found() -> None:
    state = ControlPlaneState()
    server = start_control_plane_server(state, host="127.0.0.1", port=0)
    base = _base_url(server)

    try:
        try:
            urllib_request.urlopen(f"{base}/missing", timeout=2)  # nosec B310
            assert False, "expected HTTPError"
        except HTTPError as exc:
            assert exc.code == 404
    finally:
        server.stop()


def test_control_plane_http_telemetry_provider() -> None:
    state = ControlPlaneState()
    state.telemetry_provider = lambda: {
        "signal_count": 12,
        "portfolio": {"cash": 1000.0, "equity": 1000.0, "positions": {}},
        "equity_history": [{"t": "2026-01-01T00:00:00+00:00", "equity": 1000.0, "cash": 1000.0}],
    }
    server = start_control_plane_server(state, host="127.0.0.1", port=0)
    base = _base_url(server)

    try:
        code, payload = _json_get(f"{base}/telemetry")
        assert code == 200
        assert payload["signal_count"] == 12
        assert payload["portfolio"]["cash"] == 1000.0
        assert payload["equity_history"][0]["equity"] == 1000.0
    finally:
        server.stop()


def test_control_plane_http_telemetry_history_and_analytics() -> None:
    state = ControlPlaneState()
    state.telemetry_history_provider = lambda limit: [
        {"last_updated": "2026-01-01T00:00:00+00:00", "portfolio": {"equity": 1000.0}}
    ][:limit]
    state.telemetry_analytics_provider = lambda limit: {
        "points": limit,
        "return_pct": 2.0,
        "max_drawdown_pct": -1.0,
        "duration_seconds": 30.0,
    }
    server = start_control_plane_server(state, host="127.0.0.1", port=0)
    base = _base_url(server)

    try:
        code, history_payload = _json_get(f"{base}/telemetry/history?limit=1")
        assert code == 200
        assert len(history_payload["items"]) == 1
        assert history_payload["items"][0]["portfolio"]["equity"] == 1000.0

        code, analytics_payload = _json_get(f"{base}/telemetry/analytics?limit=2")
        assert code == 200
        assert analytics_payload["points"] == 2
        assert analytics_payload["return_pct"] == 2.0
    finally:
        server.stop()


def test_control_plane_http_recorded_backtest_endpoint() -> None:
    state = ControlPlaneState()
    state.recorded_backtest_runner = lambda symbol, start_ms, end_ms, initial_cash: {
        "symbol": symbol,
        "start_ms": start_ms,
        "end_ms": end_ms,
        "initial_cash": initial_cash,
        "result": {"final_cash": 1001.0, "trades_executed": 10, "result_hash": "abc"},
    }
    server = start_control_plane_server(state, host="127.0.0.1", port=0)
    base = _base_url(server)

    try:
        code, payload = _json_get(
            f"{base}/backtests/recorded?symbol=BTCUSDT&start_ms=1&end_ms=2&initial_cash=1000"
        )
        assert code == 200
        assert payload["symbol"] == "BTCUSDT"
        assert payload["result"]["trades_executed"] == 10
    finally:
        server.stop()


def test_control_plane_http_recorded_backtest_validation_error() -> None:
    state = ControlPlaneState()
    state.recorded_backtest_runner = lambda symbol, start_ms, end_ms, initial_cash: {}
    server = start_control_plane_server(state, host="127.0.0.1", port=0)
    base = _base_url(server)

    try:
        try:
            urllib_request.urlopen(f"{base}/backtests/recorded?symbol=BTCUSDT&start_ms=x", timeout=2)  # nosec B310
            assert False, "expected HTTPError"
        except HTTPError as exc:
            assert exc.code == 400
    finally:
        server.stop()


def test_control_plane_http_recorded_backtest_async_job_flow() -> None:
    state = ControlPlaneState()
    state.recorded_backtest_jobs = BacktestJobManager(
        runner=lambda symbol, start_ms, end_ms, initial_cash: {
            "symbol": symbol,
            "start_ms": start_ms,
            "end_ms": end_ms,
            "initial_cash": initial_cash,
            "result": {"final_cash": 1002.0, "trades_executed": 3, "result_hash": "hash"},
        }
    )
    server = start_control_plane_server(state, host="127.0.0.1", port=0)
    base = _base_url(server)

    try:
        code, submit = _json_post_with_body(
            f"{base}/backtests/recorded/jobs",
            {"symbol": "BTCUSDT", "start_ms": 1, "end_ms": 2, "initial_cash": 1000.0},
        )
        assert code == 202
        job_id = submit["job_id"]

        code, status_payload = _json_get(f"{base}/backtests/recorded/jobs/{job_id}")
        assert code == 200
        assert status_payload["status"] in {"queued", "running", "succeeded"}
        assert "progress_pct" in status_payload
        assert "progress_stage" in status_payload

        code, jobs_payload = _json_get(f"{base}/backtests/recorded/jobs?limit=5")
        assert code == 200
        assert any(item["job_id"] == job_id for item in jobs_payload["items"])

        code, filtered_payload = _json_get(f"{base}/backtests/recorded/jobs?limit=5&status=succeeded")
        assert code == 200
        assert isinstance(filtered_payload["items"], list)

        code, metrics_payload = _json_get(f"{base}/backtests/recorded/jobs/metrics")
        assert code == 200
        assert "status_counts" in metrics_payload

        code, export_payload = _json_get(f"{base}/backtests/recorded/jobs/export?format=json&limit=5")
        assert code == 200
        assert isinstance(export_payload["items"], list)
    finally:
        server.stop()


def test_control_plane_http_recorded_backtest_job_cancel_and_export() -> None:
    def _slow_runner(symbol: str, start_ms: int, end_ms: int, initial_cash: float) -> dict:
        time.sleep(0.05)
        return {
            "symbol": symbol,
            "start_ms": start_ms,
            "end_ms": end_ms,
            "initial_cash": initial_cash,
            "result": {"final_cash": 1003.0, "trades_executed": 4, "result_hash": "hash2"},
        }

    state = ControlPlaneState()
    state.recorded_backtest_jobs = BacktestJobManager(runner=_slow_runner)
    server = start_control_plane_server(state, host="127.0.0.1", port=0)
    base = _base_url(server)

    try:
        code, submit = _json_post_with_body(
            f"{base}/backtests/recorded/jobs",
            {"symbol": "ETHUSDT", "start_ms": 10, "end_ms": 20, "initial_cash": 1000.0},
        )
        assert code == 202
        job_id = submit["job_id"]

        code, cancel_payload = _json_post(f"{base}/backtests/recorded/jobs/{job_id}/cancel")
        assert code == 202
        assert cancel_payload["status"] in {"canceling", "canceled", "succeeded", "failed"}

        terminal = {"succeeded", "failed", "canceled"}
        for _ in range(50):
            code, state_payload = _json_get(f"{base}/backtests/recorded/jobs/{job_id}")
            assert code == 200
            if state_payload["status"] in terminal:
                break
            time.sleep(0.01)

        code, json_export = _json_get(f"{base}/backtests/recorded/jobs/{job_id}/export?format=json")
        assert code == 200

        code2, csv_export = _text_get(f"{base}/backtests/recorded/jobs/{job_id}/export?format=csv")
        assert code2 == 200
        assert "job_id,status,symbol,start_ms,end_ms,initial_cash,final_cash,trades_executed,result_hash" in csv_export

        code3, cancel_all = _json_post_with_body(f"{base}/backtests/recorded/jobs/cancel-all", {"status": "queued"})
        assert code3 == 202
        assert "count" in cancel_all
    finally:
        server.stop()


def test_control_plane_http_auth_credentials_and_engine_run(tmp_path: Path) -> None:
    state = ControlPlaneState()
    state.auth_manager = AuthManager(tmp_path / "auth.db")
    state.exchange_symbols_provider = lambda quote, limit: ["BTCUSDT", "ETHUSDT"][:limit]
    state.strategy_catalog = ["momentum", "mean-reversion"]

    server = start_control_plane_server(state, host="127.0.0.1", port=0)
    base = _base_url(server)

    try:
        code, register = _json_post_with_body(
            f"{base}/auth/register",
            {"username": "admin1", "password": "password123", "role": "admin"},
        )
        assert code == 201
        assert register["user"]["role"] in {"admin", "local"}

        code, login = _json_post_with_body(
            f"{base}/auth/login",
            {"username": "admin1", "password": "password123"},
        )
        assert code == 200
        token = login["token"]
        auth_header = {"Authorization": f"Bearer {token}"}

        code, me = _json_get_with_headers(f"{base}/auth/me", auth_header)
        assert code == 200
        assert me["user"]["username"] == "admin1"

        code, catalog = _json_get(f"{base}/strategies/catalog")
        assert code == 200
        assert "momentum" in catalog["items"]

        code, symbols = _json_get(f"{base}/exchange/symbols?quote=USDT&limit=2")
        assert code == 200
        assert symbols["items"] == ["BTCUSDT", "ETHUSDT"]

        code, save_creds = _json_post_with_headers(
            f"{base}/users/credentials/binance",
            {"api_key": "ABCD1234", "api_secret": "SECRET9876"},
            auth_header,
        )
        assert code == 202
        assert save_creds["accepted"] is True

        code, creds = _json_get_with_headers(f"{base}/users/credentials/binance", auth_header)
        assert code == 200
        assert creds["has_credentials"] is True

        code, run_payload = _json_post_with_headers(
            f"{base}/engine/run",
            {"strategy": "momentum", "symbol": "BTCUSDT"},
            auth_header,
        )
        assert code == 202
        assert run_payload["accepted"] is True

        code, runs = _json_get_with_headers(f"{base}/engine/runs", auth_header)
        assert code == 200
        assert len(runs["items"]) >= 1
    finally:
        server.stop()