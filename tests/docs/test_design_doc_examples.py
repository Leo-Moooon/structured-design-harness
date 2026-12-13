import json
import re
from pathlib import Path

import msgspec
import pytest

from src.domain.model.brief import Brief
from src.domain.model.page import EventPage
from src.domain.model.violation import RuleId

SPECS = Path(__file__).resolve().parents[2] / "docs/specs"
DOCS = [
    ("proposal.md", "요청서, 페이지 명세, 위반 예시"),
]


def _examples(name: str, marker: str) -> dict[str, str]:
    """표시 문구 뒤에 처음 나오는 JSON 예시들을 생김새로 골라 담는다."""
    text = (SPECS / name).read_text(encoding="utf-8")
    section = text[text.index(marker) :]
    found: dict[str, str] = {}
    for block in re.findall(r"```json\n(.*?)\n```", section, flags=re.DOTALL)[:3]:
        if '"sections"' in block:
            found.setdefault("page", block)
        elif '"rule"' in block:
            found.setdefault("violation", block)
        elif '"evidence"' in block:
            found.setdefault("brief", block)
    return found


@pytest.mark.parametrize(("name", "marker"), DOCS)
def test_design_file_example_in_the_doc_decodes_with_the_real_schema(
    name: str, marker: str
) -> None:
    page = msgspec.json.decode(_examples(name, marker)["page"], type=EventPage)

    assert page.sections[0].role == "ranking"


@pytest.mark.parametrize(("name", "marker"), DOCS)
def test_violation_example_in_the_doc_uses_a_real_rule(name: str, marker: str) -> None:
    violation = json.loads(_examples(name, marker)["violation"])

    assert violation["rule"] in RuleId.__members__


def test_brief_example_in_the_proposal_decodes_with_the_real_schema() -> None:
    brief = msgspec.json.decode(
        _examples("proposal.md", "요청서, 페이지 명세, 위반 예시")["brief"], type=Brief
    )

    assert brief.evidence["prizes[0].winners"].quote == "케이크 쿠폰 5명"
