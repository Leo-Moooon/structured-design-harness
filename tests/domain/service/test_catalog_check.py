from src.domain.model.violation import RuleId
from src.domain.model.book import BookItem
from src.domain.service.catalog_check import check_catalog, check_snapshot
from tests.builders import brief, page, page_doc


def test_link_needs_an_address() -> None:
    doc = page_doc()
    doc["sections"][1]["blocks"][2] = {
        "type": "button",
        "label": "보러 가기",
        "action": "link",
    }

    [violation] = check_catalog(page(doc), brief())

    assert violation.rule == RuleId.ACTION_TARGET_INVALID
    assert violation.path == "$.sections[1].blocks[2].target"


def test_scroll_target_must_be_a_section_on_the_page() -> None:
    doc = page_doc()
    doc["sections"][1]["blocks"][2] = {
        "type": "button",
        "label": "배너로",
        "action": "scroll_to",
        "target": "banner",
    }

    [violation] = check_catalog(page(doc), brief())

    assert "banner" in violation.message


def test_data_query_outside_the_source_catalog_is_flagged() -> None:
    query = {
        "source": "most_read",
        "limit": 20,
        "genre": "판타지",
        "metric": "recommendations",
    }

    violations = check_catalog(page(), brief(book_query=query))

    assert [v.path for v in violations] == [
        "$brief.book_query.metric",
        "$brief.book_query.genre",
    ]
    assert {v.rule for v in violations} == {RuleId.DATA_QUERY_NOT_ALLOWED}


def test_snapshot_with_missing_covers_duplicates_and_short_list_is_flagged() -> None:
    items = [
        BookItem(
            rank=1,
            title="책",
            author="작가",
            cover_hue=0,
            cover_id="c1",
            edition_of="w1",
        ),
        BookItem(
            rank=2,
            title="책 개정판",
            author="작가",
            cover_hue=0,
            cover_id=None,
            edition_of="w1",
        ),
    ]

    violations = check_snapshot(items, brief().book_query)  # type: ignore[arg-type]

    assert [v.rule for v in violations] == [
        RuleId.SNAPSHOT_SHORT,
        RuleId.SNAPSHOT_COVER_MISSING,
        RuleId.SNAPSHOT_DUPLICATE,
    ]
    assert "1, 2위" in violations[2].message
