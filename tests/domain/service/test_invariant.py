from src.domain.model.violation import RuleId
from src.domain.service.invariant import check_invariants
from tests.builders import brief, page, page_doc

_SECOND_PRIZE = {"name": "에코백", "winners": 3}


def test_golden_page_keeps_all_invariants() -> None:
    assert check_invariants(page(), brief()) == []


def test_each_brief_prize_needs_one_prize_card_and_one_notice_line() -> None:
    prizes = [*brief().prizes, _SECOND_PRIZE]

    violations = check_invariants(page(), brief(prizes=prizes))

    assert [(v.rule, v.path) for v in violations] == [
        (RuleId.PRIZE_CARD_PER_PRIZE, "$.sections[1].blocks"),
        (RuleId.NOTICE_ITEM_PER_PRIZE, "$.sections[2].blocks[0].groups[0].lines"),
    ]


def test_prize_page_without_notice_is_flagged() -> None:
    doc = page_doc()
    doc["sections"] = doc["sections"][:2]

    rules = [v.rule for v in check_invariants(page(doc), brief())]

    assert rules == [RuleId.PRIZE_REQUIRES_NOTICE]


def test_participation_info_must_include_announcement() -> None:
    doc = page_doc()
    doc["sections"][1]["blocks"][0]["items"].pop()

    [violation] = check_invariants(page(doc), brief())

    assert violation.rule == RuleId.PRIZE_REQUIRES_PARTICIPATION_INFO
    assert violation.path == "$.sections[1].blocks[0].items"


def test_rank_blocks_must_cover_the_list_exactly_once() -> None:
    doc = page_doc()
    doc["sections"][0]["blocks"][1] = {
        "type": "rank_grid",
        "first_rank": 1,
        "last_rank": 10,
    }

    [violation] = check_invariants(page(doc), brief())

    assert violation.rule == RuleId.RANKS_COVER_QUERY
    assert "빠진 순위 11~20" in violation.message
    assert "겹친 순위 1" in violation.message


def test_reversed_rank_range_is_flagged() -> None:
    doc = page_doc()
    doc["sections"][0]["blocks"][1] = {
        "type": "rank_grid",
        "first_rank": 20,
        "last_rank": 2,
    }

    rules = [v.rule for v in check_invariants(page(doc), brief())]

    assert rules == [RuleId.RANK_RANGE_INVALID, RuleId.RANKS_COVER_QUERY]


def test_solid_button_on_dark_background_is_flagged() -> None:
    doc = page_doc()
    doc["sections"][1]["background"] = "section_navy"

    [violation] = check_invariants(page(doc), brief())

    assert violation.rule == RuleId.BUTTON_TONE_MISMATCH
    assert violation.path == "$.sections[1].blocks[2]"
