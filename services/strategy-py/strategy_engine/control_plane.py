from __future__ import annotations

from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from datetime import datetime, timedelta, timezone
import inspect
import json
import re
import threading
import traceback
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
    recorded_backtest_jobs: "BacktestJobManager | None" = None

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


@dataclass
class BacktestJob:
    job_id: str
    status: str
    submitted_at: str
    started_at: str | None = None
    finished_at: str | None = None
    request: dict[str, object] = field(default_factory=dict)
    result: dict[str, object] | None = None
    error: str | None = None
    cancel_requested: bool = False
    progress_processed: int = 0
    progress_total: int = 0
    progress_pct: float = 0.0
    progress_stage: str = "queued"


class BacktestJobManager:
    def __init__(
        self,
        runner: Callable[[str, int, int, float], dict[str, object]],
        history_file: Path | None = None,
        max_history_jobs: int = 1000,
        max_history_age_days: int = 30,
    ) -> None:
        self._runner = runner
        self._history_file = history_file
        self._runner_accepts_progress = len(inspect.signature(runner).parameters) >= 5
        self._max_history_jobs = max_history_jobs
        self._max_history_age_days = max_history_age_days
        self._lock = threading.Lock()
        self._jobs: dict[str, BacktestJob] = {}
        self._load_history()

    def _load_history(self) -> None:
        if self._history_file is None or not self._history_file.exists():
            return

        loaded: dict[str, BacktestJob] = {}
        for line in self._history_file.read_text(encoding="utf-8").splitlines():
            body = line.strip()
            if not body:
                continue
            payload = json.loads(body)
            if not isinstance(payload, dict):
                continue
            job = BacktestJob(
                job_id=str(payload.get("job_id", "")),
                status=str(payload.get("status", "")),
                submitted_at=str(payload.get("submitted_at", "")),
                started_at=payload.get("started_at") if isinstance(payload.get("started_at"), str) else None,
                finished_at=payload.get("finished_at") if isinstance(payload.get("finished_at"), str) else None,
                request=payload.get("request") if isinstance(payload.get("request"), dict) else {},
                result=payload.get("result") if isinstance(payload.get("result"), dict) else None,
                error=payload.get("error") if isinstance(payload.get("error"), str) else None,
                cancel_requested=bool(payload.get("cancel_requested", False)),
                progress_processed=int(payload.get("progress_processed", 0)),
                progress_total=int(payload.get("progress_total", 0)),
                progress_pct=float(payload.get("progress_pct", 0.0)),
                progress_stage=str(payload.get("progress_stage", "queued")),
            )
            if job.job_id:
                loaded[job.job_id] = job

        with self._lock:
            self._jobs.update(loaded)
            self._prune_locked()
            self._write_snapshot_locked()

    def _persist(self, job: BacktestJob) -> None:
        _ = job
        with self._lock:
            self._prune_locked()
            self._write_snapshot_locked()

    def _write_snapshot_locked(self) -> None:
        if self._history_file is None:
            return
        self._history_file.parent.mkdir(parents=True, exist_ok=True)
        items = list(self._jobs.values())
        items.sort(key=lambda item: item.submitted_at)
        with self._history_file.open("w", encoding="utf-8") as handle:
            for job in items:
                payload = {
                    "job_id": job.job_id,
                    "status": job.status,
                    "submitted_at": job.submitted_at,
                    "started_at": job.started_at,
                    "finished_at": job.finished_at,
                    "request": job.request,
                    "result": job.result,
                    "error": job.error,
                    "cancel_requested": job.cancel_requested,
                    "progress_processed": job.progress_processed,
                    "progress_total": job.progress_total,
                    "progress_pct": job.progress_pct,
                    "progress_stage": job.progress_stage,
                }
                handle.write(json.dumps(payload, sort_keys=True))
                handle.write("\n")

    @staticmethod
    def _parse_submitted(ts: str) -> datetime | None:
        try:
            return datetime.fromisoformat(ts)
        except ValueError:
            return None

    def _prune_locked(self) -> None:
        items = list(self._jobs.values())
        items.sort(key=lambda item: item.submitted_at, reverse=True)

        keep_ids: set[str] = set()
        cutoff = datetime.now(tz=timezone.utc) - timedelta(days=max(1, self._max_history_age_days))
        for index, item in enumerate(items):
            if index >= max(1, self._max_history_jobs):
                continue
            submitted = self._parse_submitted(item.submitted_at)
            if submitted is not None and submitted < cutoff:
                continue
            keep_ids.add(item.job_id)

        self._jobs = {k: v for k, v in self._jobs.items() if k in keep_ids}

    def submit(self, *, symbol: str, start_ms: int, end_ms: int, initial_cash: float) -> BacktestJob:
        job_id = str(uuid.uuid4())
        submitted_at = _now_iso()
        job = BacktestJob(
            job_id=job_id,
            status="queued",
            submitted_at=submitted_at,
            request={
                "symbol": symbol,
                "start_ms": start_ms,
                "end_ms": end_ms,
                "initial_cash": initial_cash,
            },
            progress_stage="queued",
        )
        with self._lock:
            self._jobs[job_id] = job
            self._prune_locked()
            self._write_snapshot_locked()

        thread = threading.Thread(
            target=self._run_job,
            args=(job_id, symbol, start_ms, end_ms, initial_cash),
            name=f"backtest-job-{job_id[:8]}",
            daemon=True,
        )
        thread.start()
        return job

    def _run_job(self, job_id: str, symbol: str, start_ms: int, end_ms: int, initial_cash: float) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.status = "running"
            job.started_at = _now_iso()
            job.progress_stage = "running"
            job.progress_pct = max(job.progress_pct, 1.0)
            if job.cancel_requested:
                job.status = "canceled"
                job.finished_at = _now_iso()
                job.progress_stage = "canceled"
                self._write_snapshot_locked()
                return
            self._write_snapshot_locked()

        def _progress(processed: int, total: int, stage: str) -> None:
            with self._lock:
                job = self._jobs.get(job_id)
                if job is None:
                    return
                job.progress_processed = max(0, int(processed))
                job.progress_total = max(0, int(total))
                if job.progress_total > 0:
                    pct = (job.progress_processed / job.progress_total) * 100.0
                    job.progress_pct = min(100.0, max(job.progress_pct, pct))
                job.progress_stage = stage
                self._write_snapshot_locked()

        try:
            if self._runner_accepts_progress:
                result = self._runner(symbol, start_ms, end_ms, initial_cash, _progress)
            else:
                result = self._runner(symbol, start_ms, end_ms, initial_cash)
            with self._lock:
                job = self._jobs[job_id]
                if job.cancel_requested:
                    job.status = "canceled"
                    job.finished_at = _now_iso()
                    job.progress_stage = "canceled"
                    self._write_snapshot_locked()
                    return
                job.status = "succeeded"
                job.result = result
                job.finished_at = _now_iso()
                job.progress_pct = 100.0
                job.progress_stage = "completed"
                self._write_snapshot_locked()
        except Exception as exc:  # noqa: BLE001
            with self._lock:
                job = self._jobs[job_id]
                if job.cancel_requested:
                    job.status = "canceled"
                    job.finished_at = _now_iso()
                    job.progress_stage = "canceled"
                    self._write_snapshot_locked()
                    return
                job.status = "failed"
                job.error = f"{exc}\n{traceback.format_exc()}"
                job.finished_at = _now_iso()
                job.progress_stage = "failed"
                self._write_snapshot_locked()

    def get(self, job_id: str) -> BacktestJob | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            return BacktestJob(
                job_id=job.job_id,
                status=job.status,
                submitted_at=job.submitted_at,
                started_at=job.started_at,
                finished_at=job.finished_at,
                request=dict(job.request),
                result=dict(job.result) if job.result is not None else None,
                error=job.error,
                cancel_requested=job.cancel_requested,
                progress_processed=job.progress_processed,
                progress_total=job.progress_total,
                progress_pct=job.progress_pct,
                progress_stage=job.progress_stage,
            )

    def list(self, limit: int = 50, status: str | None = None) -> list[BacktestJob]:
        resolved_limit = min(max(limit, 1), 1000)
        with self._lock:
            items = list(self._jobs.values())
            if status is not None:
                items = [item for item in items if item.status == status]
            items.sort(key=lambda item: item.submitted_at, reverse=True)
            items = items[:resolved_limit]

        out: list[BacktestJob] = []
        for job in items:
            out.append(
                BacktestJob(
                    job_id=job.job_id,
                    status=job.status,
                    submitted_at=job.submitted_at,
                    started_at=job.started_at,
                    finished_at=job.finished_at,
                    request=dict(job.request),
                    result=dict(job.result) if job.result is not None else None,
                    error=job.error,
                    cancel_requested=job.cancel_requested,
                    progress_processed=job.progress_processed,
                    progress_total=job.progress_total,
                    progress_pct=job.progress_pct,
                    progress_stage=job.progress_stage,
                )
            )
        return out

    def cancel(self, job_id: str) -> BacktestJob | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            if job.status in {"succeeded", "failed", "canceled"}:
                return BacktestJob(
                    job_id=job.job_id,
                    status=job.status,
                    submitted_at=job.submitted_at,
                    started_at=job.started_at,
                    finished_at=job.finished_at,
                    request=dict(job.request),
                    result=dict(job.result) if job.result is not None else None,
                    error=job.error,
                    cancel_requested=job.cancel_requested,
                    progress_processed=job.progress_processed,
                    progress_total=job.progress_total,
                    progress_pct=job.progress_pct,
                    progress_stage=job.progress_stage,
                )

            job.cancel_requested = True
            if job.status == "queued":
                job.status = "canceled"
                job.finished_at = _now_iso()
                job.progress_stage = "canceled"
            else:
                job.status = "canceling"
                job.progress_stage = "canceling"
            self._write_snapshot_locked()
            return BacktestJob(
                job_id=job.job_id,
                status=job.status,
                submitted_at=job.submitted_at,
                started_at=job.started_at,
                finished_at=job.finished_at,
                request=dict(job.request),
                result=dict(job.result) if job.result is not None else None,
                error=job.error,
                cancel_requested=job.cancel_requested,
                progress_processed=job.progress_processed,
                progress_total=job.progress_total,
                progress_pct=job.progress_pct,
                progress_stage=job.progress_stage,
            )

    def cancel_all(self, status_filter: str | None = None) -> list[BacktestJob]:
        targets = self.list(limit=1000, status=status_filter)
        out: list[BacktestJob] = []
        for item in targets:
            canceled = self.cancel(item.job_id)
            if canceled is not None:
                out.append(canceled)
        return out

    def export_rows(self, *, limit: int = 100, status: str | None = None) -> list[dict[str, object]]:
        rows: list[dict[str, object]] = []
        for job in self.list(limit=limit, status=status):
            result = job.result if isinstance(job.result, dict) else {}
            nested = result.get("result") if isinstance(result.get("result"), dict) else {}
            rows.append(
                {
                    "job_id": job.job_id,
                    "status": job.status,
                    "symbol": job.request.get("symbol", ""),
                    "start_ms": job.request.get("start_ms", ""),
                    "end_ms": job.request.get("end_ms", ""),
                    "initial_cash": job.request.get("initial_cash", ""),
                    "final_cash": nested.get("final_cash", ""),
                    "trades_executed": nested.get("trades_executed", ""),
                    "result_hash": nested.get("result_hash", ""),
                }
            )
        return rows

    def metrics(self) -> dict[str, object]:
        with self._lock:
            items = list(self._jobs.values())

        counts = {
            "queued": 0,
            "running": 0,
            "canceling": 0,
            "succeeded": 0,
            "failed": 0,
            "canceled": 0,
        }
        for item in items:
            if item.status in counts:
                counts[item.status] += 1
        return {
            "total_jobs": len(items),
            "queue_depth": counts["queued"] + counts["running"] + counts["canceling"],
            "status_counts": counts,
        }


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

        def _respond_text(self, status: int, body: str, content_type: str = "text/plain") -> None:
            encoded = body.encode("utf-8")
            self.send_response(status)
            self._cors_headers()
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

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
            if path == "/backtests/recorded/jobs":
                if state.recorded_backtest_jobs is None:
                    self._respond(503, {"error": "backtest_runner_unavailable"})
                    return
                limit = _query_limit(query)
                status_filter = query.get("status", [None])[0]
                if status_filter is not None and not isinstance(status_filter, str):
                    status_filter = None
                items = []
                for job in state.recorded_backtest_jobs.list(limit=limit, status=status_filter):
                    items.append(
                        {
                            "job_id": job.job_id,
                            "status": job.status,
                            "submitted_at": job.submitted_at,
                            "started_at": job.started_at,
                            "finished_at": job.finished_at,
                            "request": job.request,
                            "progress_pct": job.progress_pct,
                            "progress_stage": job.progress_stage,
                        }
                    )
                self._respond(200, {"items": items})
                return
            if path == "/backtests/recorded/jobs/export":
                if state.recorded_backtest_jobs is None:
                    self._respond(503, {"error": "backtest_runner_unavailable"})
                    return
                fmt = (query.get("format", ["json"])[0] or "json").lower()
                limit = _query_limit(query)
                status_filter = query.get("status", [None])[0]
                rows = state.recorded_backtest_jobs.export_rows(limit=limit, status=status_filter)
                if fmt == "csv":
                    header = "job_id,status,symbol,start_ms,end_ms,initial_cash,final_cash,trades_executed,result_hash"
                    lines = [header]
                    for row in rows:
                        lines.append(
                            f"{row['job_id']},{row['status']},{row['symbol']},{row['start_ms']},{row['end_ms']},"
                            f"{row['initial_cash']},{row['final_cash']},{row['trades_executed']},{row['result_hash']}"
                        )
                    self._respond_text(200, "\n".join(lines) + "\n", content_type="text/csv; charset=utf-8")
                    return
                self._respond(200, {"items": rows})
                return
            if path == "/backtests/recorded/jobs/metrics":
                if state.recorded_backtest_jobs is None:
                    self._respond(503, {"error": "backtest_runner_unavailable"})
                    return
                self._respond(200, state.recorded_backtest_jobs.metrics())
                return
            export_match = re.fullmatch(r"/backtests/recorded/jobs/([^/]+)/export", path)
            if export_match is not None:
                if state.recorded_backtest_jobs is None:
                    self._respond(503, {"error": "backtest_runner_unavailable"})
                    return
                job_id = export_match.group(1)
                job = state.recorded_backtest_jobs.get(job_id)
                if job is None:
                    self._respond(404, {"error": "not_found"})
                    return
                if job.status not in {"succeeded", "failed", "canceled"}:
                    self._respond(409, {"error": "job_not_completed", "status": job.status})
                    return

                fmt = (query.get("format", ["json"])[0] or "json").lower()
                if fmt == "csv":
                    result = job.result if isinstance(job.result, dict) else {}
                    nested = result.get("result") if isinstance(result.get("result"), dict) else {}
                    line = (
                        "job_id,status,symbol,start_ms,end_ms,initial_cash,final_cash,trades_executed,result_hash\n"
                        f"{job.job_id},{job.status},"
                        f"{job.request.get('symbol','')},{job.request.get('start_ms','')},{job.request.get('end_ms','')},"
                        f"{job.request.get('initial_cash','')},{nested.get('final_cash','')},{nested.get('trades_executed','')},"
                        f"{nested.get('result_hash','')}\n"
                    )
                    self._respond_text(200, line, content_type="text/csv; charset=utf-8")
                    return

                payload: dict[str, object] = {
                    "job_id": job.job_id,
                    "status": job.status,
                    "submitted_at": job.submitted_at,
                    "started_at": job.started_at,
                    "finished_at": job.finished_at,
                    "request": job.request,
                    "result": job.result,
                    "error": job.error,
                }
                self._respond(200, payload)
                return
            if path.startswith("/backtests/recorded/jobs/"):
                if state.recorded_backtest_jobs is None:
                    self._respond(503, {"error": "backtest_runner_unavailable"})
                    return
                job_id = path.rsplit("/", 1)[-1]
                job = state.recorded_backtest_jobs.get(job_id)
                if job is None:
                    self._respond(404, {"error": "not_found"})
                    return
                payload: dict[str, object] = {
                    "job_id": job.job_id,
                    "status": job.status,
                    "submitted_at": job.submitted_at,
                    "started_at": job.started_at,
                    "finished_at": job.finished_at,
                    "request": job.request,
                }
                if job.result is not None:
                    payload["result"] = job.result
                if job.error is not None:
                    payload["error"] = job.error
                payload["cancel_requested"] = job.cancel_requested
                payload["progress_processed"] = job.progress_processed
                payload["progress_total"] = job.progress_total
                payload["progress_pct"] = job.progress_pct
                payload["progress_stage"] = job.progress_stage
                self._respond(200, payload)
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

            if self.path == "/backtests/recorded/jobs":
                if state.recorded_backtest_jobs is None:
                    self._respond(503, {"error": "backtest_runner_unavailable"})
                    return
                try:
                    payload = self._read_json_body()
                    symbol = _body_required_str(payload, "symbol")
                    start_ms = _body_required_int(payload, "start_ms")
                    end_ms = _body_required_int(payload, "end_ms")
                    initial_cash = _body_required_float(payload, "initial_cash")
                except ValueError as exc:
                    self._respond(400, {"error": "bad_request", "detail": str(exc)})
                    return

                job = state.recorded_backtest_jobs.submit(
                    symbol=symbol,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    initial_cash=initial_cash,
                )
                self._respond(202, {"accepted": True, "job_id": job.job_id, "status": job.status})
                return

            cancel_match = re.fullmatch(r"/backtests/recorded/jobs/([^/]+)/cancel", self.path)
            if cancel_match is not None:
                if state.recorded_backtest_jobs is None:
                    self._respond(503, {"error": "backtest_runner_unavailable"})
                    return
                job_id = cancel_match.group(1)
                job = state.recorded_backtest_jobs.cancel(job_id)
                if job is None:
                    self._respond(404, {"error": "not_found"})
                    return
                self._respond(
                    202,
                    {
                        "accepted": True,
                        "job_id": job.job_id,
                        "status": job.status,
                        "cancel_requested": job.cancel_requested,
                    },
                )
                return

            if self.path == "/backtests/recorded/jobs/cancel-all":
                if state.recorded_backtest_jobs is None:
                    self._respond(503, {"error": "backtest_runner_unavailable"})
                    return
                payload = {}
                try:
                    payload = self._read_json_body()
                except ValueError:
                    payload = {}
                status_filter = payload.get("status") if isinstance(payload.get("status"), str) else None
                canceled = state.recorded_backtest_jobs.cancel_all(status_filter=status_filter)
                self._respond(
                    202,
                    {
                        "accepted": True,
                        "count": len(canceled),
                        "items": [
                            {
                                "job_id": item.job_id,
                                "status": item.status,
                                "cancel_requested": item.cancel_requested,
                            }
                            for item in canceled
                        ],
                    },
                )
                return

            self._respond(404, {"error": "not_found"})

        def _read_json_body(self) -> dict[str, object]:
            raw_len = self.headers.get("Content-Length", "0")
            try:
                body_len = int(raw_len)
            except ValueError as exc:
                raise ValueError("invalid content-length") from exc
            if body_len <= 0:
                raise ValueError("request body is required")
            raw = self.rfile.read(body_len)
            try:
                payload = json.loads(raw.decode("utf-8"))
            except Exception as exc:  # noqa: BLE001
                raise ValueError("invalid json body") from exc
            if not isinstance(payload, dict):
                raise ValueError("json body must be an object")
            return payload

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


def _body_required_str(payload: dict[str, object], key: str) -> str:
    raw = payload.get(key)
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(f"missing required body field: {key}")
    return raw.strip()


def _body_required_int(payload: dict[str, object], key: str) -> int:
    raw = payload.get(key)
    if isinstance(raw, int):
        return raw
    raise ValueError(f"invalid integer body field: {key}")


def _body_required_float(payload: dict[str, object], key: str) -> float:
    raw = payload.get(key)
    if isinstance(raw, (int, float)):
        return float(raw)
    raise ValueError(f"invalid float body field: {key}")