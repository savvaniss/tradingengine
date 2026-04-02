from __future__ import annotations

from pathlib import Path
import json
from typing import Any


class FileTopicStreamBus:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _topic_file(self, topic: str) -> Path:
        return self.root / f"{topic}.ndjson"

    def publish(self, topic: str, event: dict[str, Any]) -> int:
        topic_path = self._topic_file(topic)
        with topic_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, sort_keys=True))
            handle.write("\n")

        # Return new line count as offset token.
        with topic_path.open("r", encoding="utf-8") as handle:
            return sum(1 for _ in handle)

    def consume(self, topic: str, offset: int = 0, max_items: int = 100) -> tuple[list[dict[str, Any]], int]:
        topic_path = self._topic_file(topic)
        if not topic_path.exists():
            return [], offset

        out: list[dict[str, Any]] = []
        with topic_path.open("r", encoding="utf-8") as handle:
            for index, line in enumerate(handle, start=1):
                if index <= offset:
                    continue
                if len(out) >= max_items:
                    break
                body = line.strip()
                if not body:
                    continue
                out.append(json.loads(body))

        return out, offset + len(out)
