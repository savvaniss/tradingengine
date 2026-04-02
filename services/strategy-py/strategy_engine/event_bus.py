from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
from typing import Any, Protocol

from .schema_runtime import RuntimeEventValidator


class EventPublisher(Protocol):
    def publish(self, event: dict[str, Any]) -> None:
        ...

    def publish_many(self, events: tuple[dict[str, Any], ...]) -> None:
        ...


@dataclass
class InMemoryEventPublisher:
    events: list[dict[str, Any]]
    validator: RuntimeEventValidator | None = None

    def publish(self, event: dict[str, Any]) -> None:
        if self.validator is not None:
            self.validator.validate(event)
        self.events.append(event)

    def publish_many(self, events: tuple[dict[str, Any], ...]) -> None:
        if self.validator is not None:
            for event in events:
                self.validator.validate(event)
        self.events.extend(events)


class NdjsonFileEventPublisher:
    def __init__(self, file_path: Path, validator: RuntimeEventValidator | None = None) -> None:
        self.file_path = file_path
        self.validator = validator
        self.file_path.parent.mkdir(parents=True, exist_ok=True)

    def publish(self, event: dict[str, Any]) -> None:
        self.publish_many((event,))

    def publish_many(self, events: tuple[dict[str, Any], ...]) -> None:
        if self.validator is not None:
            for event in events:
                self.validator.validate(event)
        with self.file_path.open("a", encoding="utf-8") as handle:
            for event in events:
                handle.write(json.dumps(event, sort_keys=True))
                handle.write("\n")
