from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import uuid
from typing import Callable

from .event_bus import EventPublisher


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


SignalFn = Callable[[float], tuple[str, float, dict[str, float | str | bool]]]


@dataclass(frozen=True)
class RegisteredStrategy:
    strategy_id: str
    symbol: str
    strategy_version: str
    signal_fn: SignalFn


class StrategySupervisor:
    def __init__(self, event_publisher: EventPublisher | None = None) -> None:
        self.event_publisher = event_publisher
        self._strategies: dict[str, RegisteredStrategy] = {}
        self._paused: set[str] = set()
        self._emergency_stop = False

    def register(
        self,
        strategy_id: str,
        symbol: str,
        signal_fn: SignalFn,
        strategy_version: str = "v1",
    ) -> None:
        self._strategies[strategy_id] = RegisteredStrategy(
            strategy_id=strategy_id,
            symbol=symbol,
            strategy_version=strategy_version,
            signal_fn=signal_fn,
        )

    def pause_strategy(self, strategy_id: str) -> None:
        self._paused.add(strategy_id)

    def resume_strategy(self, strategy_id: str) -> None:
        self._paused.discard(strategy_id)

    def emergency_stop(self) -> None:
        self._emergency_stop = True

    def clear_emergency_stop(self) -> None:
        self._emergency_stop = False

    def paused_strategies(self) -> tuple[str, ...]:
        return tuple(sorted(self._paused))

    def run_cycle(self, prices_by_symbol: dict[str, float]) -> tuple[dict[str, object], ...]:
        if self._emergency_stop:
            return ()

        out: list[dict[str, object]] = []
        for strategy_id in sorted(self._strategies.keys()):
            strategy = self._strategies[strategy_id]

            if strategy_id in self._paused:
                continue
            if strategy.symbol not in prices_by_symbol:
                continue

            side, confidence, features = strategy.signal_fn(float(prices_by_symbol[strategy.symbol]))
            event: dict[str, object] = {
                "event_id": str(uuid.uuid4()),
                "event_type": "strategy.signal.generated",
                "event_version": "v1",
                "occurred_at": _now_iso(),
                "trace_id": str(uuid.uuid4()),
                "strategy_id": strategy.strategy_id,
                "strategy_version": strategy.strategy_version,
                "symbol": strategy.symbol,
                "side": side,
                "confidence": float(confidence),
                "features": features,
            }
            out.append(event)

        events = tuple(out)
        if self.event_publisher is not None and events:
            self.event_publisher.publish_many(events)
        return events


def make_deterministic_signal(price: float) -> tuple[str, float, dict[str, float | str | bool]]:
    side = "BUY" if int(price) % 2 == 0 else "SELL"
    confidence = 0.6 if side == "BUY" else 0.55
    return side, confidence, {"price": price, "deterministic": True}