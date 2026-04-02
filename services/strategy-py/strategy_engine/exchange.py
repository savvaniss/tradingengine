from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class OrderRequest:
    symbol: str
    side: str
    quantity: Decimal
    price: Decimal


@dataclass(frozen=True)
class OrderAck:
    order_id: str
    status: str


class ExchangeAdapter(Protocol):
    def submit_order(self, request: OrderRequest) -> OrderAck:
        ...

    def cancel_order(self, order_id: str) -> OrderAck:
        ...

    def get_order_status(self, order_id: str) -> OrderAck:
        ...


class InMemoryExchangeSimulator:
    def __init__(self) -> None:
        self._seq = 0
        self._orders: dict[str, str] = {}

    def submit_order(self, request: OrderRequest) -> OrderAck:
        self._seq += 1
        order_id = f"sim-{self._seq}"
        self._orders[order_id] = "ACKNOWLEDGED"
        return OrderAck(order_id=order_id, status="ACKNOWLEDGED")

    def cancel_order(self, order_id: str) -> OrderAck:
        if order_id not in self._orders:
            return OrderAck(order_id=order_id, status="UNKNOWN")
        self._orders[order_id] = "CANCELED"
        return OrderAck(order_id=order_id, status="CANCELED")

    def get_order_status(self, order_id: str) -> OrderAck:
        status = self._orders.get(order_id, "UNKNOWN")
        return OrderAck(order_id=order_id, status=status)
