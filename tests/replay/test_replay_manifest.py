from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import pytest

from strategy_engine.replay_manifest import build_manifest_checksum, load_manifest


def _write_manifest(tmp_path: Path, payload: dict) -> Path:
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_manifest_load_success(tmp_path: Path) -> None:
    start = datetime.now(tz=timezone.utc)
    end = start + timedelta(minutes=10)
    payload = {
        "session_id": "s-1",
        "version": "v1",
        "source": "historical",
        "clock_mode": "step",
        "start_time": start.isoformat(),
        "end_time": end.isoformat(),
        "event_files": ["events/1.ndjson"],
    }
    payload["checksum"] = build_manifest_checksum(payload)

    manifest = load_manifest(_write_manifest(tmp_path, payload))
    assert manifest.session_id == "s-1"
    assert manifest.clock_mode == "step"


def test_manifest_rejects_bad_checksum(tmp_path: Path) -> None:
    start = datetime.now(tz=timezone.utc)
    end = start + timedelta(minutes=1)
    payload = {
        "session_id": "s-2",
        "version": "v1",
        "source": "recorded_live",
        "clock_mode": "accelerated",
        "start_time": start.isoformat(),
        "end_time": end.isoformat(),
        "event_files": ["events/2.ndjson"],
        "checksum": "bad",
    }

    with pytest.raises(ValueError, match="checksum"):
        load_manifest(_write_manifest(tmp_path, payload))
