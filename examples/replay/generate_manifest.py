#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
import sys

sys.path.insert(0, str(ROOT / "services" / "strategy-py"))

from strategy_engine.replay_manifest import build_manifest_checksum  # noqa: E402


def main() -> None:
    payload = {
        "session_id": "example-session-1",
        "version": "v1",
        "source": "historical",
        "clock_mode": "step",
        "start_time": "2026-01-01T00:00:00+00:00",
        "end_time": "2026-01-01T00:10:00+00:00",
        "event_files": ["events.ndjson"],
    }
    payload["checksum"] = build_manifest_checksum(payload)

    out = Path(__file__).resolve().parent / "manifest.json"
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"written {out}")


if __name__ == "__main__":
    main()
