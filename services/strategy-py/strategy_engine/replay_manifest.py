from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
from typing import Any


@dataclass(frozen=True)
class ReplayManifest:
    session_id: str
    version: str
    source: str
    clock_mode: str
    start_time: datetime
    end_time: datetime
    event_files: tuple[str, ...]
    checksum: str


def _parse_ts(value: str) -> datetime:
    normalized = value.replace("Z", "+00:00")
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _compute_checksum(payload: dict[str, Any]) -> str:
    serializable = dict(payload)
    serializable.pop("checksum", None)
    body = json.dumps(serializable, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(body).hexdigest()


def _require(obj: dict[str, Any], key: str) -> Any:
    if key not in obj:
        raise ValueError(f"manifest missing field: {key}")
    return obj[key]


def load_manifest(path: Path) -> ReplayManifest:
    payload = json.loads(path.read_text(encoding="utf-8"))

    session_id = str(_require(payload, "session_id"))
    version = str(_require(payload, "version"))
    source = str(_require(payload, "source"))
    clock_mode = str(_require(payload, "clock_mode"))
    start_time = _parse_ts(str(_require(payload, "start_time")))
    end_time = _parse_ts(str(_require(payload, "end_time")))
    event_files_raw = _require(payload, "event_files")
    checksum = str(_require(payload, "checksum"))

    if version != "v1":
        raise ValueError("unsupported manifest version")
    if source not in {"historical", "recorded_live"}:
        raise ValueError("invalid source")
    if clock_mode not in {"realtime", "accelerated", "step"}:
        raise ValueError("invalid clock_mode")
    if not isinstance(event_files_raw, list) or not event_files_raw:
        raise ValueError("event_files must be a non-empty list")
    if start_time >= end_time:
        raise ValueError("start_time must be before end_time")

    calculated = _compute_checksum(payload)
    if checksum != calculated:
        raise ValueError("manifest checksum mismatch")

    event_files = tuple(str(item) for item in event_files_raw)
    return ReplayManifest(
        session_id=session_id,
        version=version,
        source=source,
        clock_mode=clock_mode,
        start_time=start_time,
        end_time=end_time,
        event_files=event_files,
        checksum=checksum,
    )


def build_manifest_checksum(payload_without_checksum: dict[str, Any]) -> str:
    return _compute_checksum(payload_without_checksum)
