from pathlib import Path

from strategy_engine.contract_validation import validate_contracts


def test_contracts_validate_in_repo() -> None:
    root = Path(__file__).resolve().parents[2]
    issues = validate_contracts(root)
    assert issues == []
