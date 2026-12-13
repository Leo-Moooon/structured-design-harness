from src.domain.model.violation import RuleId
from src.domain.service.fact_check import check_facts
from tests.builders import TODAY, brief, page, page_doc


def test_golden_page_states_only_supported_facts() -> None:
    assert check_facts(page(), brief(), TODAY, brief_ready=True) == []


def test_unready_brief_blocks_the_page() -> None:
    [violation] = check_facts(page(), brief(), TODAY, brief_ready=False)

    assert violation.rule == RuleId.BRIEF_NOT_READY


def test_reference_to_missing_brief_field_is_flagged() -> None:
    doc = page_doc()
    doc["sections"][1]["blocks"][1]["prize"] = {"$brief": "prizes[3]"}

    [violation] = check_facts(page(doc), brief(), TODAY, brief_ready=True)

    assert violation.rule == RuleId.BRIEF_REF_UNRESOLVED
    assert violation.path == "$.sections[1].blocks[1].prize"


def test_only_fact_fields_can_be_referenced() -> None:
    doc = page_doc()
    doc["hero"]["subtitle"] = "{{inferred[0]}}"
    doc["sections"][1]["blocks"][1]["prize"] = {"$brief": "announce_date"}

    violations = check_facts(page(doc), brief(inferred=["x"]), TODAY, brief_ready=True)

    assert [(v.rule, v.path) for v in violations] == [
        (RuleId.BRIEF_REF_INVALID, "$.hero.subtitle"),
        (RuleId.BRIEF_REF_INVALID, "$.sections[1].blocks[1].prize"),
    ]


def test_copy_claims_must_match_brief_values() -> None:
    doc = page_doc()
    doc["hero"]["subtitle"] = "추첨으로 30명, 12/20 발표, 백 명 더, 10:00 오픈"

    [violation] = check_facts(page(doc), brief(), TODAY, brief_ready=True)

    assert violation.rule == RuleId.FACT_LITERAL_UNSUPPORTED
    assert violation.path == "$.hero.subtitle"
    for claim in ("30명", "2026.12.20", "100명", "10:00"):
        assert claim in violation.message


def test_copy_claims_that_match_the_brief_pass() -> None:
    doc = page_doc()
    doc["hero"]["subtitle"] = "12월 18일 발표, 이용권 10명, TOP 20, 1~20위"

    assert check_facts(page(doc), brief(), TODAY, brief_ready=True) == []


def test_numbers_inside_templates_are_not_literals() -> None:
    doc = page_doc()
    doc["hero"]["subtitle"] = "{{prizes[0].winners}}명에게 드려요"

    assert check_facts(page(doc), brief(), TODAY, brief_ready=True) == []
