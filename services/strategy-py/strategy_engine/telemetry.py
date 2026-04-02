from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import threading
from typing import Any


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


@dataclass
class RuntimeTelemetry:
    max_points_per_symbol: int = 120
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _market_latest: dict[str, float] = field(default_factory=dict)
    _market_history: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    _signal_count: int = 0
    _execution_attempts: int = 0
    _execution_accepted: int = 0
    _execution_blocked: int = 0
    _last_updated: str = field(default_factory=_now_iso)

    def update_market_prices(self, prices_by_symbol: dict[str, float]) -> None:
        ts = _now_iso()
        with self._lock:
            self._last_updated = ts
            for symbol, price in prices_by_symbol.items():
                self._market_latest[symbol] = float(price)
                series = self._market_history.setdefault(symbol, [])
                series.append({"t": ts, "price": float(price)})
                if len(series) > self.max_points_per_symbol:
                    del series[0 : len(series) - self.max_points_per_symbol]

    def add_signals(self, count: int) -> None:
        if count <= 0:
            return
        with self._lock:
            self._signal_count += count
            self._last_updated = _now_iso()

    def add_execution_outcomes(self, attempts: int, accepted: int, blocked: int) -> None:
        if attempts <= 0:
            return
        with self._lock:
            self._execution_attempts += attempts
            self._execution_accepted += max(0, accepted)
            self._execution_blocked += max(0, blocked)
            self._last_updated = _now_iso()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            history_copy = {k: list(v) for k, v in self._market_history.items()}
            return {
                "last_updated": self._last_updated,
                "market_latest": dict(self._market_latest),
                "market_history": history_copy,
                "signal_count": self._signal_count,
                "execution": {
                    "attempts": self._execution_attempts,
                    "accepted": self._execution_accepted,
                    "blocked": self._execution_blocked,
                },
            }