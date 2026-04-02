from __future__ import annotations

from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from datetime import datetime, timedelta, timezone
import base64
import hashlib
import hmac
import inspect
import json
import os
import re
import secrets
import sqlite3
import threading
import traceback
import uuid
from urllib.parse import parse_qs, urlsplit
from urllib import request as urllib_request
from typing import Callable, cast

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
    auth_manager: "AuthManager | None" = None
    strategy_catalog: list[str] = field(
        default_factory=lambda: [
            "momentum",
            "mean-reversion",
            "market-making",
            "arbitrage",
            "grid",
            "dca",
        ]
    )
    exchange_symbols_provider: Callable[[str, int], list[str]] | None = None
    engine_run_manager: "EngineRunManager" = field(default_factory=lambda: EngineRunManager())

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
            request_payload = payload.get("request")
            request_data = request_payload if isinstance(request_payload, dict) else {}
            result_payload = payload.get("result")
            result_data = result_payload if isinstance(result_payload, dict) else None
            job = BacktestJob(
                job_id=str(payload.get("job_id", "")),
                status=str(payload.get("status", "")),
                submitted_at=str(payload.get("submitted_at", "")),
                started_at=payload.get("started_at") if isinstance(payload.get("started_at"), str) else None,
                finished_at=payload.get("finished_at") if isinstance(payload.get("finished_at"), str) else None,
                request=cast(dict[str, object], request_data),
                result=cast(dict[str, object] | None, result_data),
                error=payload.get("error") if isinstance(payload.get("error"), str) else None,
                cancel_requested=bool(payload.get("cancel_requested", False)),
                progress_processed=_as_int(payload.get("progress_processed"), 0),
                progress_total=_as_int(payload.get("progress_total"), 0),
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
                progress_runner = cast(
                    Callable[[str, int, int, float, Callable[[int, int, str], None]], dict[str, object]],
                    self._runner,
                )
                result = progress_runner(symbol, start_ms, end_ms, initial_cash, _progress)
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
            nested_raw = result.get("result")
            nested = nested_raw if isinstance(nested_raw, dict) else {}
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


@dataclass
class EngineRun:
    run_id: str
    user_id: int
    username: str
    strategy: str
    symbol: str
    status: str
    created_at: str
    exchange: str = "binance"


class EngineRunManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: dict[str, EngineRun] = {}

    def create(self, *, user_id: int, username: str, strategy: str, symbol: str) -> EngineRun:
        run = EngineRun(
            run_id=str(uuid.uuid4()),
            user_id=user_id,
            username=username,
            strategy=strategy,
            symbol=symbol,
            status="running",
            created_at=_now_iso(),
        )
        with self._lock:
            self._items[run.run_id] = run
        return run

    def list(self, *, user_id: int | None = None) -> list[EngineRun]:
        with self._lock:
            values = list(self._items.values())
        values.sort(key=lambda item: item.created_at, reverse=True)
        if user_id is None:
            return values
        return [item for item in values if item.user_id == user_id]


class AuthManager:
    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._lock = threading.Lock()
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock:
            with self._conn() as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        username TEXT UNIQUE NOT NULL,
                        password_hash TEXT NOT NULL,
                        salt TEXT NOT NULL,
                        role TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS sessions (
                        token TEXT PRIMARY KEY,
                        user_id INTEGER NOT NULL,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY(user_id) REFERENCES users(id)
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS binance_credentials (
                        user_id INTEGER PRIMARY KEY,
                        api_key TEXT NOT NULL,
                        api_secret TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        FOREIGN KEY(user_id) REFERENCES users(id)
                    )
                    """
                )

    @staticmethod
    def _hash_password(password: str, salt: bytes) -> str:
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120000)
        return base64.b64encode(digest).decode("ascii")

    @staticmethod
    def _decode_b64(value: str) -> bytes:
        return base64.b64decode(value.encode("ascii"))

    def register(self, username: str, password: str, requested_role: str | None = None) -> dict[str, object]:
        clean = username.strip().lower()
        if len(clean) < 3:
            raise ValueError("username must be at least 3 characters")
        if len(password) < 8:
            raise ValueError("password must be at least 8 characters")

        role = requested_role if requested_role in {"admin", "local"} else "local"
        with self._lock:
            with self._conn() as conn:
                existing_count = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
                if int(existing_count) == 0:
                    role = "admin"
                salt = os.urandom(16)
                salt_b64 = base64.b64encode(salt).decode("ascii")
                password_hash = self._hash_password(password, salt)
                try:
                    cur = conn.execute(
                        "INSERT INTO users(username, password_hash, salt, role, created_at) VALUES (?, ?, ?, ?, ?)",
                        (clean, password_hash, salt_b64, role, _now_iso()),
                    )
                except sqlite3.IntegrityError as exc:
                    raise ValueError("username already exists") from exc
                if cur.lastrowid is None:
                    raise ValueError("failed to persist user")
                user_id = cur.lastrowid
        return {"user_id": user_id, "username": clean, "role": role}

    def login(self, username: str, password: str) -> dict[str, object]:
        clean = username.strip().lower()
        with self._lock:
            with self._conn() as conn:
                row = conn.execute(
                    "SELECT id, username, role, password_hash, salt FROM users WHERE username = ?",
                    (clean,),
                ).fetchone()
                if row is None:
                    raise ValueError("invalid username or password")
                digest = self._hash_password(password, self._decode_b64(str(row["salt"])))
                if not hmac.compare_digest(digest, str(row["password_hash"])):
                    raise ValueError("invalid username or password")
                token = secrets.token_urlsafe(32)
                conn.execute(
                    "INSERT INTO sessions(token, user_id, created_at) VALUES (?, ?, ?)",
                    (token, _as_int(row["id"]), _now_iso()),
                )

        return {
            "token": token,
            "user": {
                "id": _as_int(row["id"]),
                "username": str(row["username"]),
                "role": str(row["role"]),
            },
        }

    def user_from_token(self, token: str) -> dict[str, object] | None:
        with self._lock:
            with self._conn() as conn:
                row = conn.execute(
                    """
                    SELECT u.id AS id, u.username AS username, u.role AS role
                    FROM sessions s
                    JOIN users u ON s.user_id = u.id
                    WHERE s.token = ?
                    """,
                    (token,),
                ).fetchone()
        if row is None:
            return None
        return {"id": _as_int(row["id"]), "username": str(row["username"]), "role": str(row["role"])}

    def set_binance_credentials(self, *, user_id: int, api_key: str, api_secret: str) -> None:
        if not api_key.strip() or not api_secret.strip():
            raise ValueError("api_key and api_secret are required")
        with self._lock:
            with self._conn() as conn:
                conn.execute(
                    """
                    INSERT INTO binance_credentials(user_id, api_key, api_secret, updated_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(user_id)
                    DO UPDATE SET
                        api_key = excluded.api_key,
                        api_secret = excluded.api_secret,
                        updated_at = excluded.updated_at
                    """,
                    (user_id, api_key.strip(), api_secret.strip(), _now_iso()),
                )

    def get_binance_credentials(self, *, user_id: int) -> dict[str, object] | None:
        with self._lock:
            with self._conn() as conn:
                row = conn.execute(
                    "SELECT api_key, api_secret, updated_at FROM binance_credentials WHERE user_id = ?",
                    (user_id,),
                ).fetchone()
        if row is None:
            return None
        key = str(row["api_key"])
        secret = str(row["api_secret"])
        return {
            "api_key_masked": f"{key[:4]}...{key[-4:]}" if len(key) >= 8 else "***",
            "api_secret_masked": f"{secret[:2]}...{secret[-2:]}" if len(secret) >= 4 else "***",
            "updated_at": str(row["updated_at"]),
            "has_credentials": True,
        }


def fetch_binance_symbols(quote_asset: str = "USDT", limit: int = 200) -> list[str]:
    q = quote_asset.strip().upper() if quote_asset.strip() else "USDT"
    req = urllib_request.Request("https://api.binance.com/api/v3/exchangeInfo", method="GET")
    with urllib_request.urlopen(req, timeout=10) as response:  # nosec B310
        payload = json.loads(response.read().decode("utf-8"))
    symbols = payload.get("symbols") if isinstance(payload, dict) else []
    out: list[str] = []
    if isinstance(symbols, list):
        for item in symbols:
            if not isinstance(item, dict):
                continue
            if str(item.get("status", "")) != "TRADING":
                continue
            if str(item.get("quoteAsset", "")) != q:
                continue
            symbol = item.get("symbol")
            if isinstance(symbol, str):
                out.append(symbol)
                if len(out) >= max(1, limit):
                    break
    return out


def _build_handler(state: ControlPlaneState) -> type[BaseHTTPRequestHandler]:
    class _Handler(BaseHTTPRequestHandler):
        def _cors_headers(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type,Authorization")

        def _auth_manager(self) -> AuthManager:
            if state.auth_manager is None:
                state.auth_manager = AuthManager(Path("runtime/control-plane/auth.db"))
            return state.auth_manager

        def _bearer_token(self) -> str | None:
            raw = self.headers.get("Authorization", "")
            if not raw.startswith("Bearer "):
                return None
            token = raw[7:].strip()
            return token if token else None

        def _require_auth(self) -> dict[str, object] | None:
            token = self._bearer_token()
            if token is None:
                self._respond(401, {"error": "unauthorized", "detail": "missing bearer token"})
                return None
            user = self._auth_manager().user_from_token(token)
            if user is None:
                self._respond(401, {"error": "unauthorized", "detail": "invalid token"})
                return None
            return user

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
                telemetry_payload = state.telemetry_provider() if state.telemetry_provider is not None else {}
                self._respond(200, telemetry_payload)
                return
            if path == "/strategies/catalog":
                self._respond(200, {"items": state.strategy_catalog})
                return
            if path == "/exchange/symbols":
                quote = query.get("quote", ["USDT"])[0] or "USDT"
                limit = min(max(_query_limit(query), 1), 500)
                try:
                    provider = state.exchange_symbols_provider or fetch_binance_symbols
                    symbols = provider(str(quote), limit)
                    self._respond(200, {"exchange": "binance", "quote": str(quote).upper(), "items": symbols})
                    return
                except Exception as exc:  # noqa: BLE001
                    self._respond(502, {"error": "exchange_unavailable", "detail": str(exc)})
                    return
            if path == "/auth/me":
                user = self._require_auth()
                if user is None:
                    return
                self._respond(200, {"user": user})
                return
            if path == "/users/credentials/binance":
                user = self._require_auth()
                if user is None:
                    return
                creds = self._auth_manager().get_binance_credentials(user_id=_user_id(user))
                self._respond(200, creds or {"has_credentials": False})
                return
            if path == "/engine/runs":
                user = self._require_auth()
                if user is None:
                    return
                as_admin = str(user.get("role")) == "admin"
                items = state.engine_run_manager.list(user_id=None if as_admin else _user_id(user))
                self._respond(
                    200,
                    {
                        "items": [
                            {
                                "run_id": item.run_id,
                                "user_id": item.user_id,
                                "username": item.username,
                                "strategy": item.strategy,
                                "symbol": item.symbol,
                                "status": item.status,
                                "exchange": item.exchange,
                                "created_at": item.created_at,
                            }
                            for item in items
                        ]
                    },
                )
                return
            if path == "/telemetry/history":
                limit = _query_limit(query)
                history_items = (
                    state.telemetry_history_provider(limit)
                    if state.telemetry_history_provider is not None
                    else []
                )
                self._respond(200, {"items": history_items})
                return
            if path == "/telemetry/analytics":
                limit = _query_limit(query)
                analytics_payload = (
                    state.telemetry_analytics_provider(limit)
                    if state.telemetry_analytics_provider is not None
                    else {
                        "points": 0,
                        "return_pct": 0.0,
                        "max_drawdown_pct": 0.0,
                        "duration_seconds": 0.0,
                    }
                )
                self._respond(200, analytics_payload)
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
                    nested_raw = result.get("result")
                    nested = nested_raw if isinstance(nested_raw, dict) else {}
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

            if self.path == "/auth/register":
                try:
                    payload = self._read_json_body()
                    username = _body_required_str(payload, "username")
                    password = _body_required_str(payload, "password")
                    raw_role = payload.get("role")
                    role: str | None = raw_role if isinstance(raw_role, str) else None
                    user = self._auth_manager().register(username=username, password=password, requested_role=role)
                except ValueError as exc:
                    self._respond(400, {"error": "bad_request", "detail": str(exc)})
                    return
                self._respond(201, {"accepted": True, "user": user})
                return

            if self.path == "/auth/login":
                try:
                    payload = self._read_json_body()
                    username = _body_required_str(payload, "username")
                    password = _body_required_str(payload, "password")
                    auth = self._auth_manager().login(username=username, password=password)
                except ValueError as exc:
                    self._respond(401, {"error": "unauthorized", "detail": str(exc)})
                    return
                self._respond(200, {"accepted": True, **auth})
                return

            if self.path == "/users/credentials/binance":
                user = self._require_auth()
                if user is None:
                    return
                try:
                    payload = self._read_json_body()
                    api_key = _body_required_str(payload, "api_key")
                    api_secret = _body_required_str(payload, "api_secret")
                    self._auth_manager().set_binance_credentials(
                        user_id=_user_id(user),
                        api_key=api_key,
                        api_secret=api_secret,
                    )
                except ValueError as exc:
                    self._respond(400, {"error": "bad_request", "detail": str(exc)})
                    return
                self._respond(202, {"accepted": True})
                return

            if self.path == "/engine/run":
                user = self._require_auth()
                if user is None:
                    return
                try:
                    payload = self._read_json_body()
                    strategy = _body_required_str(payload, "strategy")
                    symbol = _body_required_str(payload, "symbol")
                    if strategy not in state.strategy_catalog:
                        raise ValueError("unsupported strategy")
                    creds = self._auth_manager().get_binance_credentials(user_id=_user_id(user))
                    if creds is None:
                        self._respond(409, {"error": "missing_credentials", "detail": "binance credentials required"})
                        return
                except ValueError as exc:
                    self._respond(400, {"error": "bad_request", "detail": str(exc)})
                    return

                run = state.engine_run_manager.create(
                    user_id=_user_id(user),
                    username=str(user["username"]),
                    strategy=strategy,
                    symbol=symbol,
                )
                self._respond(
                    202,
                    {
                        "accepted": True,
                        "run": {
                            "run_id": run.run_id,
                            "strategy": run.strategy,
                            "symbol": run.symbol,
                            "status": run.status,
                            "created_at": run.created_at,
                        },
                    },
                )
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
                raw_status = payload.get("status")
                status_filter: str | None = raw_status if isinstance(raw_status, str) else None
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


def _as_int(value: object, default: int | None = None) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            pass
    if default is not None:
        return default
    raise ValueError("value is not convertible to int")


def _user_id(user: dict[str, object]) -> int:
    raw = user.get("id")
    return _as_int(raw)