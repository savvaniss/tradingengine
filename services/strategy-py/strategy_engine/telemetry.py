from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import threading
from typing import Any


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


@dataclass
class RuntimeTelemetry:
    initial_cash: float = 100000.0
    max_points_per_symbol: int = 120
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _market_latest: dict[str, float] = field(default_factory=dict)
    _market_history: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    _positions: dict[str, float] = field(default_factory=dict)
    _signal_count: int = 0
    _execution_attempts: int = 0
    _execution_accepted: int = 0
    _execution_blocked: int = 0
    _cash: float = field(init=False)
    _equity_latest: float = field(init=False)
    _equity_history: list[dict[str, Any]] = field(default_factory=list)
    _strategy_state: dict[str, dict[str, Any]] = field(default_factory=dict)
    _last_updated: str = field(default_factory=_now_iso)

    def __post_init__(self) -> None:
        self._cash = float(self.initial_cash)
        self._equity_latest = float(self.initial_cash)
        self._append_equity(self._last_updated)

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
            self._append_equity(ts)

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

    def record_execution_fill(
        self,
        symbol: str,
        side: str,
        quantity: float,
        price: float,
        strategy_id: str | None = None,
    ) -> None:
        if quantity <= 0 or price <= 0:
            return
        if side not in {"BUY", "SELL"}:
            return

        ts = _now_iso()
        signed_qty = quantity if side == "BUY" else -quantity
        with self._lock:
            self._positions[symbol] = self._positions.get(symbol, 0.0) + signed_qty
            self._cash -= signed_qty * price
            self._market_latest[symbol] = float(price)
            if strategy_id:
                state = self._strategy_state.setdefault(strategy_id, {"cash": 0.0, "positions": {}})
                state_positions = state["positions"]
                state_positions[symbol] = float(state_positions.get(symbol, 0.0)) + signed_qty
                state["cash"] = float(state["cash"]) - signed_qty * price
            self._last_updated = ts
            self._append_equity(ts)

    def _append_equity(self, ts: str) -> None:
        equity = self._cash
        for symbol, qty in self._positions.items():
            equity += qty * self._market_latest.get(symbol, 0.0)
        self._equity_latest = equity
        self._equity_history.append({"t": ts, "equity": equity, "cash": self._cash})
        if len(self._equity_history) > self.max_points_per_symbol:
            del self._equity_history[0 : len(self._equity_history) - self.max_points_per_symbol]

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            history_copy = {k: list(v) for k, v in self._market_history.items()}
            peak_equity = self.initial_cash
            max_drawdown = 0.0
            for item in self._equity_history:
                equity = float(item["equity"])
                if equity > peak_equity:
                    peak_equity = equity
                if peak_equity > 0:
                    drawdown = ((equity - peak_equity) / peak_equity) * 100.0
                    if drawdown < max_drawdown:
                        max_drawdown = drawdown

            current_drawdown = 0.0
            if peak_equity > 0:
                current_drawdown = ((self._equity_latest - peak_equity) / peak_equity) * 100.0

            strategy_rows: list[dict[str, Any]] = []
            for strategy_id in sorted(self._strategy_state.keys()):
                state = self._strategy_state[strategy_id]
                cash = float(state["cash"])
                positions = dict(state["positions"])
                equity = cash
                for symbol, qty in positions.items():
                    equity += float(qty) * self._market_latest.get(symbol, 0.0)
                strategy_rows.append(
                    {
                        "strategy_id": strategy_id,
                        "equity": equity,
                        "cash": cash,
                        "positions": positions,
                    }
                )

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
                "portfolio": {
                    "cash": self._cash,
                    "equity": self._equity_latest,
                    "positions": dict(self._positions),
                },
                "equity_history": list(self._equity_history),
                "drawdown": {
                    "current_pct": current_drawdown,
                    "max_pct": max_drawdown,
                },
                "strategy_pnl": strategy_rows,
            }