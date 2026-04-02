from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
from typing import Any


@dataclass(frozen=True)
class StoredEvent:
    event_id: str
    event_type: str
    payload: dict[str, Any]


def load_ndjson_events(path: Path) -> list[StoredEvent]:
    if not path.exists():
        return []

    out: list[StoredEvent] = []
    for idx, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        body = line.strip()
        if not body:
            continue
        payload = json.loads(body)

        event_id = payload.get("event_id")
        event_type = payload.get("event_type")
        if not isinstance(event_id, str) or not isinstance(event_type, str):
            raise ValueError(f"invalid event at line {idx}: missing event_id/event_type")

        out.append(StoredEvent(event_id=event_id, event_type=event_type, payload=payload))

    return out
