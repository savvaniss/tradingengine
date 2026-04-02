#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "strategy-py"))

from strategy_engine.backtesting import run_backtest_from_recorded_data  # noqa: E402


def _parse_utc_to_ms(value: str) -> int:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return int(dt.timestamp() * 1000)


def main() -> int:
    parser = argparse.ArgumentParser(description="Backtest using recorded market data")
    parser.add_argument("--data-root", type=Path, default=Path("runtime/market-data"))
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--start-utc", required=True)
    parser.add_argument("--end-utc", required=True)
    parser.add_argument("--initial-cash", type=float, default=1000.0)
    args = parser.parse_args()

    result = run_backtest_from_recorded_data(
        data_root=args.data_root,
        symbol=args.symbol,
        start_ms=_parse_utc_to_ms(args.start_utc),
        end_ms=_parse_utc_to_ms(args.end_utc),
        initial_cash=args.initial_cash,
    )
    print(f"final_cash={result.final_cash}")
    print(f"trades_executed={result.trades_executed}")
    print(f"result_hash={result.result_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())