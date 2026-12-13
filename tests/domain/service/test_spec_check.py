import msgspec

from src.domain.model.violation import RuleId
from src.domain.service.spec_check import check_spec
from tests.builders import brief, page, page_doc, spec


def test_golden_page_follows_the_spec() -> None:
    assert check_spec(page(), brief(), spec()) == []


def test_sections_out_of_spec_order_are_flagged() -> None:
    doc = page_doc()
    doc["sections"] = [doc["sections"][1], doc["sections"][0], doc["sections"][2]]

    [violation] = check_spec(page(doc), brief(), spec())

    assert violation.rule == RuleId.SPEC_SECTION_ORDER
    assert violation.path == "$.sections[1].role"


def test_notice_section_is_required_when_there_are_prizes() -> None:
    doc = page_doc()
    doc["sections"] = doc["sections"][:2]

    [violation] = check_spec(page(doc), brief(), spec())

    assert violation.rule == RuleId.SPEC_SECTION_REQUIRED
    assert "notice" in violation.message


def test_block_not_allowed_in_its_section_is_flagged() -> None:
    doc = page_doc()
    doc["sections"][0]["blocks"].append(
        {"type": "prize_card", "prize": {"$brief": "prizes[0]"}}
    )

    [violation] = check_spec(page(doc), brief(), spec())

    assert violation.rule == RuleId.SPEC_BLOCK_NOT_ALLOWED
    assert violation.path == "$.sections[0].blocks[2]"


def test_prize_sections_are_not_allowed_without_prizes_in_the_brief() -> None:
    violations = check_spec(page(), brief(prizes=[]), spec())

    assert [(v.rule, v.path) for v in violations] == [
        (RuleId.SPEC_SECTION_NOT_ALLOWED, "$.sections[1]"),
        (RuleId.SPEC_SECTION_NOT_ALLOWED, "$.sections[2]"),
    ]


def test_page_of_another_event_type_is_flagged() -> None:
    other = msgspec.structs.replace(spec(), event_type="banner")  # type: ignore[arg-type]

    [violation] = check_spec(page(), brief(), other)

    assert violation.rule == RuleId.SPEC_UNKNOWN_TYPE
