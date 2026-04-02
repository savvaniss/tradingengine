from __future__ import annotations

import json
from pathlib import Path
from decimal import Decimal

from strategy_engine.replay_manifest import build_manifest_checksum
from strategy_engine.replay_runner import ReplayRunConfig, run_replay_session


def test_replay_runner_with_manifest(tmp_path: Path) -> None:
    events = tmp_path / "events.ndjson"
    events.write_text('{"timestamp":1,"price":100.0}\n{"timestamp":2,"price":101.0}\n', encoding="utf-8")

    payload = {
        "session_id": "run-1",
        "version": "v1",
        "source": "historical",
        "clock_mode": "step",
        "start_time": "2026-01-01T00:00:00+00:00",
        "end_time": "2026-01-01T00:01:00+00:00",
        "event_files": ["events.ndjson"],
    }
    payload["checksum"] = build_manifest_checksum(payload)

    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    result = run_replay_session(manifest, ReplayRunConfig(initial_cash=Decimal("100")))
    assert result.trades_executed == 2
    assert len(result.result_hash) == 64
