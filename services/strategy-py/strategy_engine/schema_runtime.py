from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class RuntimeSchemaError(Exception):
    message: str

    def __str__(self) -> str:
        return self.message


class RuntimeEventValidator:
    def __init__(self, root: Path) -> None:
        self._schema_by_event_type: dict[str, dict[str, Any]] = {}
        events_root = root / "contracts" / "events"
        for path in events_root.glob("*.json"):
            schema = json.loads(path.read_text(encoding="utf-8"))
            props = schema.get("properties", {})
            event_type_const = props.get("event_type", {}).get("const")
            if isinstance(event_type_const, str):
                self._schema_by_event_type[event_type_const] = schema

    def validate(self, event: dict[str, Any]) -> None:
        event_type = event.get("event_type")
        if not isinstance(event_type, str):
            raise RuntimeSchemaError("event_type missing or invalid")

        schema = self._schema_by_event_type.get(event_type)
        if schema is None:
            raise RuntimeSchemaError(f"no schema loaded for event_type={event_type}")

        required = schema.get("required", [])
        for key in required:
            if key not in event:
                raise RuntimeSchemaError(f"missing required field: {key}")

        properties = schema.get("properties", {})
        additional_allowed = bool(schema.get("additionalProperties", True))

        for key, value in event.items():
            if key not in properties:
                if not additional_allowed:
                    raise RuntimeSchemaError(f"unexpected field: {key}")
                continue

            rules = properties[key]
            if "const" in rules and value != rules["const"]:
                raise RuntimeSchemaError(f"field {key} must equal {rules['const']}")
            if "enum" in rules and value not in rules["enum"]:
                raise RuntimeSchemaError(f"field {key} must be one of {rules['enum']}")

            typ = rules.get("type")
            if typ == "string" and not isinstance(value, str):
                raise RuntimeSchemaError(f"field {key} must be string")
            if typ == "number" and not isinstance(value, (int, float)):
                raise RuntimeSchemaError(f"field {key} must be number")
            if typ == "boolean" and not isinstance(value, bool):
                raise RuntimeSchemaError(f"field {key} must be boolean")

            if isinstance(value, (int, float)):
                minimum = rules.get("minimum")
                if minimum is not None and value < minimum:
                    raise RuntimeSchemaError(f"field {key} must be >= {minimum}")
