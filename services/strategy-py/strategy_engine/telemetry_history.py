from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
from typing import Any


def _parse_iso(ts: str) -> datetime | None:
    try:
        return datetime.fromisoformat(ts)
    except ValueError:
        return None


@dataclass
class TelemetryHistoryStore:
    path: Path

    def append(self, snapshot: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(snapshot, sort_keys=True) + "\n")

    def read(self, limit: int = 200) -> list[dict[str, Any]]:
        if limit <= 0:
            return []
        if not self.path.exists():
            return []

        lines = self.path.read_text(encoding="utf-8").splitlines()
        trimmed = lines[-limit:]

        out: list[dict[str, Any]] = []
        for line in trimmed:
            line = line.strip()
            if not line:
                continue
            payload = json.loads(line)
            if isinstance(payload, dict):
                out.append(payload)
        return out

    def analytics(self, limit: int = 200) -> dict[str, Any]:
        rows = self.read(limit=limit)
        if not rows:
            return {
                "points": 0,
                "return_pct": 0.0,
                "max_drawdown_pct": 0.0,
                "duration_seconds": 0.0,
            }

        equities: list[float] = []
        times: list[datetime] = []
        for row in rows:
            portfolio = row.get("portfolio", {})
            equity_raw = portfolio.get("equity") if isinstance(portfolio, dict) else None
            if isinstance(equity_raw, (int, float)):
                equities.append(float(equity_raw))

            ts_raw = row.get("last_updated")
            if isinstance(ts_raw, str):
                parsed = _parse_iso(ts_raw)
                if parsed is not None:
                    times.append(parsed)

        if not equities:
            return {
                "points": 0,
                "return_pct": 0.0,
                "max_drawdown_pct": 0.0,
                "duration_seconds": 0.0,
            }

        start_equity = equities[0]
        end_equity = equities[-1]
        if start_equity == 0:
            return_pct = 0.0
        else:
            return_pct = ((end_equity - start_equity) / start_equity) * 100.0

        peak = equities[0]
        max_drawdown = 0.0
        for value in equities:
            if value > peak:
                peak = value
            if peak > 0:
                drawdown = ((value - peak) / peak) * 100.0
                if drawdown < max_drawdown:
                    max_drawdown = drawdown

        duration_seconds = 0.0
        if len(times) >= 2:
            duration_seconds = max(0.0, (times[-1] - times[0]).total_seconds())

        return {
            "points": len(equities),
            "start_equity": start_equity,
            "end_equity": end_equity,
            "return_pct": return_pct,
            "max_drawdown_pct": max_drawdown,
            "duration_seconds": duration_seconds,
        }