from __future__ import annotations

from dataclasses import dataclass
import uuid

from .event_bus import EventPublisher
from .events import make_order_lifecycle_event
from .exchange import ExchangeAdapter

LIFECYCLE_STATUS_ALLOWED = {
    "SUBMITTED",
    "ACKNOWLEDGED",
    "PARTIALLY_FILLED",
    "FILLED",
    "CANCELED",
    "REJECTED",
}
TERMINAL_STATUSES = {"FILLED", "CANCELED", "REJECTED"}


@dataclass(frozen=True)
class TrackedOrder:
    order_id: str
    symbol: str
    last_status: str


@dataclass(frozen=True)
class ReconcileBatchOutcome:
    polled_count: int
    emitted_count: int
    remaining_open_count: int
    emitted_events: tuple[dict, ...]


class OrderReconciliationWorker:
    def __init__(self) -> None:
        self._tracked: dict[str, TrackedOrder] = {}

    def track(self, order_id: str, symbol: str, initial_status: str = "ACKNOWLEDGED") -> None:
        self._tracked[order_id] = TrackedOrder(
            order_id=order_id,
            symbol=symbol,
            last_status=initial_status,
        )

    def tracked_order_ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._tracked.keys()))

    def tracked_orders_snapshot(self) -> tuple[TrackedOrder, ...]:
        return tuple(self._tracked[k] for k in sorted(self._tracked.keys()))

    def load_tracked_orders(self, orders: tuple[TrackedOrder, ...]) -> None:
        self._tracked = {o.order_id: o for o in orders}

    def reconcile_once(
        self,
        adapter: ExchangeAdapter,
        exchange_name: str = "SIMULATED",
        event_publisher: EventPublisher | None = None,
    ) -> ReconcileBatchOutcome:
        emitted: list[dict] = []
        ids = sorted(self._tracked.keys())

        for order_id in ids:
            current = self._tracked[order_id]
            latest = adapter.get_order_status(order_id)
            new_status = latest.status

            # Ignore unknown statuses that are not represented in the lifecycle contract.
            if new_status not in LIFECYCLE_STATUS_ALLOWED:
                continue

            if new_status != current.last_status:
                event = make_order_lifecycle_event(
                    order_id=order_id,
                    status=new_status,
                    exchange=exchange_name,
                    symbol=current.symbol,
                    trace_id=str(uuid.uuid4()),
                )
                emitted.append(event)
                self._tracked[order_id] = TrackedOrder(
                    order_id=current.order_id,
                    symbol=current.symbol,
                    last_status=new_status,
                )

            if new_status in TERMINAL_STATUSES:
                self._tracked.pop(order_id, None)

        events = tuple(emitted)
        if event_publisher is not None and events:
            event_publisher.publish_many(events)

        return ReconcileBatchOutcome(
            polled_count=len(ids),
            emitted_count=len(events),
            remaining_open_count=len(self._tracked),
            emitted_events=events,
        )