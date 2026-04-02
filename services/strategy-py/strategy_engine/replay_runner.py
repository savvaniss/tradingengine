from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import json
from pathlib import Path
from typing import Any

from .replay import ReplayConfig, ReplayResult, run_replay
from .replay_manifest import load_manifest


@dataclass(frozen=True)
class ReplayRunConfig:
    initial_cash: Decimal
    fee_bps: Decimal = Decimal("0")
    slippage_bps: Decimal = Decimal("0")


def _load_events_from_file(path: Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        events.append(json.loads(line))
    return events


def run_replay_session(manifest_path: Path, config: ReplayRunConfig) -> ReplayResult:
    manifest = load_manifest(manifest_path)

    root = manifest_path.parent
    merged_events: list[dict[str, Any]] = []
    for rel in manifest.event_files:
        merged_events.extend(_load_events_from_file(root / rel))

    return run_replay(
        merged_events,
        ReplayConfig(
            initial_cash=config.initial_cash,
            fee_bps=config.fee_bps,
            slippage_bps=config.slippage_bps,
        ),
    )
