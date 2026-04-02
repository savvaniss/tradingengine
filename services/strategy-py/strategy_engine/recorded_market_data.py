from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any


def _utc_day_key(timestamp_ms: int) -> str:
    dt = datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc)
    return dt.strftime("%Y-%m-%d")


def _parse_day_key(day_key: str) -> datetime:
    return datetime.strptime(day_key, "%Y-%m-%d").replace(tzinfo=timezone.utc)


@dataclass(frozen=True)
class RecordedPoint:
    timestamp: int
    price: float
    symbol: str
    source: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "price": self.price,
            "symbol": self.symbol,
            "source": self.source,
        }


class RecordedMarketDataStore:
    """Daily-partitioned NDJSON store for multi-week and multi-month market data."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _symbol_dir(self, symbol: str) -> Path:
        safe = symbol.upper().replace("/", "_")
        path = self.root / safe
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _day_file(self, symbol: str, timestamp_ms: int) -> Path:
        return self._symbol_dir(symbol) / f"{_utc_day_key(timestamp_ms)}.ndjson"

    def list_symbols(self) -> list[str]:
        out: list[str] = []
        for path in sorted(self.root.iterdir()):
            if path.is_dir():
                out.append(path.name)
        return out

    def append_point(self, point: RecordedPoint) -> None:
        path = self._day_file(point.symbol, point.timestamp)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(point.to_dict(), sort_keys=True))
            handle.write("\n")

    def append_price(
        self,
        *,
        symbol: str,
        timestamp_ms: int,
        price: float,
        source: str = "unknown",
    ) -> None:
        self.append_point(
            RecordedPoint(
                timestamp=int(timestamp_ms),
                price=float(price),
                symbol=symbol,
                source=source,
            )
        )

    def load_range(self, symbol: str, start_ms: int, end_ms: int) -> list[dict[str, Any]]:
        if end_ms < start_ms:
            raise ValueError("end_ms must be >= start_ms")

        symbol_dir = self._symbol_dir(symbol)
        if not symbol_dir.exists():
            return []

        out: list[dict[str, Any]] = []
        for path in sorted(symbol_dir.glob("*.ndjson")):
            for line in path.read_text(encoding="utf-8").splitlines():
                body = line.strip()
                if not body:
                    continue
                payload = json.loads(body)
                ts = payload.get("timestamp")
                price = payload.get("price")
                if not isinstance(ts, int):
                    continue
                if not isinstance(price, (int, float)):
                    continue
                if ts < start_ms or ts > end_ms:
                    continue
                out.append(
                    {
                        "timestamp": ts,
                        "price": float(price),
                        "symbol": payload.get("symbol", symbol),
                    }
                )

        out.sort(key=lambda item: int(item["timestamp"]))
        return out

    def prune_older_than(self, *, symbol: str, keep_days: int, now_epoch_s: float | None = None) -> int:
        if keep_days < 1:
            raise ValueError("keep_days must be >= 1")

        now_dt = datetime.fromtimestamp(now_epoch_s, tz=timezone.utc) if now_epoch_s else datetime.now(tz=timezone.utc)
        cutoff_day = (now_dt - timedelta(days=keep_days)).date()
        symbol_dir = self._symbol_dir(symbol)
        pruned = 0

        for path in sorted(symbol_dir.glob("*.ndjson")):
            day_key = path.stem
            try:
                day_dt = _parse_day_key(day_key)
            except ValueError:
                continue
            if day_dt.date() < cutoff_day:
                path.unlink(missing_ok=True)
                pruned += 1

        return pruned

    def compact_day(self, *, symbol: str, day_key: str) -> int:
        path = self._symbol_dir(symbol) / f"{day_key}.ndjson"
        if not path.exists():
            return 0

        latest_by_ts: dict[int, dict[str, Any]] = {}
        original_rows = 0
        for line in path.read_text(encoding="utf-8").splitlines():
            body = line.strip()
            if not body:
                continue
            payload = json.loads(body)
            ts = payload.get("timestamp")
            price = payload.get("price")
            if not isinstance(ts, int) or not isinstance(price, (int, float)):
                continue
            original_rows += 1
            latest_by_ts[ts] = {
                "timestamp": ts,
                "price": float(price),
                "symbol": payload.get("symbol", symbol),
                "source": payload.get("source", "unknown"),
            }

        compacted_rows = [latest_by_ts[k] for k in sorted(latest_by_ts.keys())]
        with path.open("w", encoding="utf-8") as handle:
            for row in compacted_rows:
                handle.write(json.dumps(row, sort_keys=True))
                handle.write("\n")

        dropped = original_rows - len(compacted_rows)
        return max(0, dropped)