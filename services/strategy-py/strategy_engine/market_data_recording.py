from __future__ import annotations

from dataclasses import dataclass
import json
import time
from urllib.parse import urlencode
from urllib import request as urllib_request

from .recorded_market_data import RecordedMarketDataStore


@dataclass(frozen=True)
class BinanceKline:
    open_time_ms: int
    close_time_ms: int
    close_price: float


class BinancePublicKlineClient:
    def __init__(self, base_url: str = "https://api.binance.com", timeout_seconds: int = 10) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def fetch_klines(
        self,
        *,
        symbol: str,
        interval: str,
        start_time_ms: int,
        end_time_ms: int | None = None,
        limit: int = 1000,
    ) -> list[BinanceKline]:
        params: dict[str, str] = {
            "symbol": symbol,
            "interval": interval,
            "startTime": str(start_time_ms),
            "limit": str(limit),
        }
        if end_time_ms is not None:
            params["endTime"] = str(end_time_ms)

        url = f"{self.base_url}/api/v3/klines?{urlencode(params)}"
        with urllib_request.urlopen(url, timeout=self.timeout_seconds) as response:  # nosec B310
            payload = json.loads(response.read().decode("utf-8"))

        out: list[BinanceKline] = []
        for row in payload:
            if not isinstance(row, list) or len(row) < 7:
                continue
            open_time = row[0]
            close_price = row[4]
            close_time = row[6]
            if not isinstance(open_time, int) or not isinstance(close_time, int):
                continue
            out.append(
                BinanceKline(
                    open_time_ms=open_time,
                    close_time_ms=close_time,
                    close_price=float(close_price),
                )
            )
        return out


def record_klines_range(
    *,
    store: RecordedMarketDataStore,
    client: BinancePublicKlineClient,
    symbol: str,
    interval: str,
    start_time_ms: int,
    end_time_ms: int,
    source: str = "binance-spot",
    request_limit: int = 1000,
    throttle_seconds: float = 0.2,
) -> int:
    if end_time_ms < start_time_ms:
        raise ValueError("end_time_ms must be >= start_time_ms")

    cursor = start_time_ms
    written = 0

    while cursor <= end_time_ms:
        rows = client.fetch_klines(
            symbol=symbol,
            interval=interval,
            start_time_ms=cursor,
            end_time_ms=end_time_ms,
            limit=request_limit,
        )
        if not rows:
            break

        for row in rows:
            ts = row.close_time_ms
            if ts < start_time_ms or ts > end_time_ms:
                continue
            store.append_price(
                symbol=symbol,
                timestamp_ms=ts,
                price=row.close_price,
                source=source,
            )
            written += 1

        cursor = rows[-1].close_time_ms + 1
        time.sleep(max(0.0, throttle_seconds))

    return written