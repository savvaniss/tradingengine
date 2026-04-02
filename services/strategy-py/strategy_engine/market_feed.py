from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .event_stream import FileTopicStreamBus


@dataclass(frozen=True)
class MarketFeedBatch:
    prices_by_symbol: dict[str, float]
    next_offset: int
    consumed_count: int


def extract_price(event: dict[str, Any]) -> tuple[str, float] | None:
    symbol = event.get("symbol")
    if not isinstance(symbol, str) or not symbol:
        return None

    close = event.get("close")
    if isinstance(close, (int, float)):
        return symbol, float(close)

    price = event.get("price")
    if isinstance(price, (int, float)):
        return symbol, float(price)

    return None


def consume_market_prices(
    bus: FileTopicStreamBus,
    topic: str,
    offset: int,
    max_items: int = 500,
) -> MarketFeedBatch:
    events, next_offset = bus.consume(topic, offset=offset, max_items=max_items)
    prices: dict[str, float] = {}
    for event in events:
        extracted = extract_price(event)
        if extracted is None:
            continue
        symbol, value = extracted
        prices[symbol] = value

    return MarketFeedBatch(
        prices_by_symbol=prices,
        next_offset=next_offset,
        consumed_count=len(events),
    )