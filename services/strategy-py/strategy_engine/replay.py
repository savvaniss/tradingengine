from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from typing import Any, Callable


def _q(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class ReplayConfig:
    initial_cash: Decimal
    fee_bps: Decimal = Decimal("0")
    slippage_bps: Decimal = Decimal("0")


@dataclass(frozen=True)
class ReplayResult:
    final_cash: Decimal
    trades_executed: int
    result_hash: str


def _canonical_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for event in events:
        if "timestamp" not in event or "price" not in event:
            raise ValueError("each event must include timestamp and price")
    return sorted(events, key=lambda e: (e["timestamp"], str(e["price"])))


def run_replay(
    events: list[dict[str, Any]],
    config: ReplayConfig,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> ReplayResult:
    if config.initial_cash < 0:
        raise ValueError("initial_cash must be non-negative")
    if config.fee_bps < 0 or config.slippage_bps < 0:
        raise ValueError("fee_bps and slippage_bps must be non-negative")

    ordered = _canonical_events(events)
    total = len(ordered)
    if progress_callback is not None:
        progress_callback(0, total, "starting")

    cash = config.initial_cash
    trades = 0

    fee_ratio = config.fee_bps / Decimal("10000")
    slippage_ratio = config.slippage_bps / Decimal("10000")

    for idx, event in enumerate(ordered, start=1):
        price = Decimal(str(event["price"]))

        # Deterministic placeholder decision rule to keep replay reproducible.
        side = "BUY" if int(price) % 2 == 0 else "SELL"

        fee = _q(price * fee_ratio)
        slippage = _q(price * slippage_ratio)

        if side == "BUY":
            cash = cash - Decimal("1") - fee - slippage
        else:
            cash = cash + Decimal("1") - fee - slippage

        trades += 1
        if progress_callback is not None:
            if idx == total or idx % max(1, total // 100) == 0:
                progress_callback(idx, total, "replay")

    final_cash = _q(cash)

    hash_payload = {
        "final_cash": str(final_cash),
        "trades_executed": trades,
        "events": ordered,
        "fee_bps": str(config.fee_bps),
        "slippage_bps": str(config.slippage_bps),
    }
    result_hash = hashlib.sha256(
        json.dumps(hash_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    return ReplayResult(
        final_cash=final_cash,
        trades_executed=trades,
        result_hash=result_hash,
    )
