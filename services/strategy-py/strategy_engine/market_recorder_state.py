from __future__ import annotations

import json
from pathlib import Path


def load_recorder_cursor(state_file: Path) -> int | None:
    if not state_file.exists():
        return None
    payload = json.loads(state_file.read_text(encoding="utf-8"))
    value = payload.get("next_start_ms")
    if not isinstance(value, int):
        raise ValueError("invalid recorder state: next_start_ms must be int")
    return value


def save_recorder_cursor(state_file: Path, next_start_ms: int) -> None:
    state_file.parent.mkdir(parents=True, exist_ok=True)
    payload = {"next_start_ms": int(next_start_ms)}
    state_file.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")