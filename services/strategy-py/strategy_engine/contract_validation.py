from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path


@dataclass(frozen=True)
class ValidationIssue:
    path: str
    message: str


def validate_contracts(root: Path) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []

    contract_root = root / "contracts"
    if not contract_root.exists():
        return [ValidationIssue(path=str(contract_root), message="contracts directory missing")]

    for file_path in contract_root.rglob("*.json"):
        try:
            payload = json.loads(file_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            issues.append(ValidationIssue(path=str(file_path), message=f"invalid json: {exc}"))
            continue

        file_name = file_path.name
        if ".v" not in file_name:
            issues.append(ValidationIssue(path=str(file_path), message="filename must include version marker '.v'"))

        required_keys = {"$schema", "$id", "type"}
        missing = sorted(k for k in required_keys if k not in payload)
        if missing:
            issues.append(
                ValidationIssue(path=str(file_path), message=f"missing required keys: {', '.join(missing)}")
            )

    return issues


def run_validation(root: Path) -> int:
    issues = validate_contracts(root)
    if not issues:
        print("contracts validation passed")
        return 0

    print("contracts validation failed")
    for issue in issues:
        print(f"- {issue.path}: {issue.message}")
    return 1
