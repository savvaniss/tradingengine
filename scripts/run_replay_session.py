#!/usr/bin/env python3
from __future__ import annotations

import argparse
from decimal import Decimal
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "strategy-py"))

from strategy_engine.replay_runner import ReplayRunConfig, run_replay_session  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run deterministic replay from manifest")
    parser.add_argument("manifest", type=Path, help="Path to replay manifest JSON")
    parser.add_argument("--initial-cash", type=Decimal, default=Decimal("1000"))
    parser.add_argument("--fee-bps", type=Decimal, default=Decimal("0"))
    parser.add_argument("--slippage-bps", type=Decimal, default=Decimal("0"))
    args = parser.parse_args()

    result = run_replay_session(
        args.manifest,
        ReplayRunConfig(
            initial_cash=args.initial_cash,
            fee_bps=args.fee_bps,
            slippage_bps=args.slippage_bps,
        ),
    )

    print(f"final_cash={result.final_cash}")
    print(f"trades_executed={result.trades_executed}")
    print(f"result_hash={result.result_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
