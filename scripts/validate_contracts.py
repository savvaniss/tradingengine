#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "strategy-py"))

from strategy_engine.contract_validation import run_validation  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(run_validation(ROOT))
