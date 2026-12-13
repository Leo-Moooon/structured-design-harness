import json
from pathlib import Path

from src.domain.model.violation import RuleId
from src.domain.service.validator import validate_page
from tests.builders import brief, context, page, spec

REPO = Path(__file__).resolve().parents[2]


def test_golden_example_passes_every_layer() -> None:
    assert validate_page(page(), brief(), context()) == []


def test_golden_example_is_approved_against_the_current_spec_version() -> None:
    meta = json.loads(
        (REPO / "specs/golden/ranking_with_participation/meta.json").read_text(
            encoding="utf-8"
        )
    )

    assert meta["spec_version"] == spec().version


def test_every_rule_has_a_test_that_asserts_it() -> None:
    """규칙마다 그 규칙을 어긴 예시가 테스트에 하나 이상 있어야 한다."""
    text = "\n".join(
        p.read_text(encoding="utf-8") for p in (REPO / "tests").rglob("test_*.py")
    )
    missing = [name for name in RuleId.__members__ if f"RuleId.{name}" not in text]

    assert missing == []
