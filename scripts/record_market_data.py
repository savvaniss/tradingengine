#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "strategy-py"))

from strategy_engine.market_data_recording import BinancePublicKlineClient, record_klines_range  # noqa: E402
from strategy_engine.recorded_market_data import RecordedMarketDataStore  # noqa: E402


def _parse_utc_to_ms(value: str) -> int:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return int(dt.timestamp() * 1000)


def main() -> int:
    parser = argparse.ArgumentParser(description="Record real Binance market data into local store")
    parser.add_argument("--data-root", type=Path, default=Path("runtime/market-data"))
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--interval", default="1m")
    parser.add_argument("--start-utc", required=True, help="ISO8601 UTC start, e.g. 2026-01-01T00:00:00+00:00")
    parser.add_argument("--end-utc", required=True, help="ISO8601 UTC end, e.g. 2026-02-01T00:00:00+00:00")
    parser.add_argument("--source", default="binance-spot")
    parser.add_argument("--base-url", default="https://api.binance.com")
    args = parser.parse_args()

    start_ms = _parse_utc_to_ms(args.start_utc)
    end_ms = _parse_utc_to_ms(args.end_utc)

    store = RecordedMarketDataStore(args.data_root)
    client = BinancePublicKlineClient(base_url=args.base_url)

    written = record_klines_range(
        store=store,
        client=client,
        symbol=args.symbol,
        interval=args.interval,
        start_time_ms=start_ms,
        end_time_ms=end_ms,
        source=args.source,
    )
    print(f"recorded_points={written}")
    print(f"data_root={args.data_root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())