from src.domain.model.book import BookItem
from src.infrastructure.html_renderer import HtmlRenderer
from tests.builders import brief, page, page_doc


def test_brief_references_are_rendered_as_values() -> None:
    html = HtmlRenderer().render(page(), brief(), [])

    assert "2026.12.01 ~ 2026.12.14" in html
    assert "북클럽 1개월 이용권" in html
    assert "10명" in html
    assert "{{" not in html


def test_collapsed_rank_list_is_closed_details_with_data_titles() -> None:
    doc = page_doc()
    doc["sections"][0]["blocks"][1] = {
        "type": "rank_grid",
        "first_rank": 2,
        "last_rank": 10,
    }
    doc["sections"][0]["blocks"].append(
        {"type": "rank_list", "first_rank": 11, "last_rank": 20}
    )
    books = [
        BookItem(rank=r, title=f"책{r}", author="작가", cover_hue=10)
        for r in range(1, 21)
    ]

    html = HtmlRenderer().render(page(doc), brief(), books)

    assert "<details><summary>11~20위 펼쳐 보기</summary>" in html
    assert "책20" in html


def test_text_is_escaped() -> None:
    doc = page_doc()
    doc["hero"]["title"] = "<script>alert(1)</script>"

    html = HtmlRenderer().render(page(doc), brief(), [])

    assert "<script>alert" not in html


def test_unconfirmed_inferred_values_are_not_rendered() -> None:
    html = HtmlRenderer().render(
        page(), brief(inferred=["announce_date", "prizes[0].winners"]), []
    )

    assert "2026.12.18" not in html
    assert "(확인 전)" in html
    assert "10명" not in html


def test_prize_card_pointing_at_a_non_prize_does_not_crash() -> None:
    doc = page_doc()
    doc["sections"][1]["blocks"][1]["prize"] = {"$brief": "announce_date"}

    assert "(경품 없음)" in HtmlRenderer().render(page(doc), brief(), [])
