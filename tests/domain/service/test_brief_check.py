from src.domain.model.brief import Evidence
from src.domain.model.violation import RuleId
from src.domain.service.validator import validate_brief
from tests.builders import GOLDEN, brief, context


def _evidence(**overrides: Evidence) -> dict[str, Evidence]:
    current = dict(brief().evidence)
    current.update(overrides)
    return current


def test_golden_brief_is_ready() -> None:
    report = validate_brief(brief(), context())

    assert report.ready


def test_fact_without_evidence_is_a_violation() -> None:
    evidence = _evidence()
    del evidence["announce_date"]

    report = validate_brief(brief(evidence=evidence), context())

    [violation] = report.violations
    assert violation.rule == RuleId.BRIEF_MISSING_EVIDENCE
    assert violation.path == "$brief.announce_date"


def test_quote_must_appear_in_the_cited_turn() -> None:
    evidence = _evidence(announce_date=Evidence(turn=0, quote="발표 12/19"))

    [violation] = validate_brief(brief(evidence=evidence), context()).violations

    assert violation.rule == RuleId.BRIEF_EVIDENCE_NOT_FOUND


def test_plausible_date_not_backed_by_its_quote_is_a_mismatch() -> None:
    report = validate_brief(brief(announce_date="2026-12-19"), context())

    [violation] = report.violations
    assert violation.rule == RuleId.BRIEF_EVIDENCE_MISMATCH
    assert violation.path == "$brief.announce_date"


def test_answer_in_a_later_turn_can_be_evidence() -> None:
    evidence = _evidence(announce_date=Evidence(turn=1, quote="발표는 12/19예요"))
    turns = (GOLDEN["request"], "발표는 12/19예요")

    report = validate_brief(
        brief(announce_date="2026-12-19", evidence=evidence), context(*turns)
    )

    assert report.ready


def test_empty_required_field_becomes_a_question() -> None:
    evidence = _evidence()
    del evidence["announce_date"]

    report = validate_brief(brief(announce_date=None, evidence=evidence), context())

    assert report.violations == []
    [question] = report.questions
    assert question.field == "announce_date"
    assert "발표일" in question.question


def test_inferred_value_is_asked_back_instead_of_trusted() -> None:
    evidence = _evidence()
    del evidence["book_query.metric"]

    report = validate_brief(
        brief(evidence=evidence, inferred=["book_query.metric"]), context()
    )

    assert report.violations == []
    assert [q.field for q in report.questions] == ["book_query.metric"]


def test_metric_needs_a_matching_word_in_the_quote() -> None:
    evidence = _evidence(**{"book_query.metric": Evidence(turn=0, quote="에세이")})

    [violation] = validate_brief(brief(evidence=evidence), context()).violations

    assert violation.rule == RuleId.BRIEF_EVIDENCE_MISMATCH
    assert violation.path == "$brief.book_query.metric"


def test_winners_must_be_a_head_count_not_a_digit_of_a_date() -> None:
    prizes = [{"name": "북클럽 1개월 이용권", "winners": 14}]
    evidence = _evidence(**{"prizes[0].winners": Evidence(turn=0, quote="12/14 기준")})

    [violation] = validate_brief(
        brief(prizes=prizes, evidence=evidence), context()
    ).violations

    assert violation.rule == RuleId.BRIEF_EVIDENCE_MISMATCH
    assert violation.path == "$brief.prizes[0].winners"


def test_quote_cut_inside_a_number_is_not_evidence() -> None:
    prizes = [{"name": "북클럽 1개월 이용권", "winners": 1}]
    evidence = _evidence(**{"prizes[0].winners": Evidence(turn=0, quote="이용권 1")})

    [violation] = validate_brief(
        brief(prizes=prizes, evidence=evidence), context()
    ).violations

    assert violation.rule == RuleId.BRIEF_EVIDENCE_NOT_FOUND


def test_year_of_a_date_is_checked_too() -> None:
    [violation] = validate_brief(
        brief(announce_date="2031-12-18"), context()
    ).violations

    assert violation.rule == RuleId.BRIEF_EVIDENCE_MISMATCH


def test_reversed_period_is_invalid() -> None:
    evidence = _evidence(period=Evidence(turn=0, quote="12/14~12/1"))
    turns = (GOLDEN["request"] + " 12/14~12/1",)

    report = validate_brief(
        brief(period={"start": "2026-12-14", "end": "2026-12-01"}, evidence=evidence),
        context(*turns),
    )

    assert RuleId.BRIEF_VALUE_INVALID in [v.rule for v in report.violations]


def test_metric_criterion_word_is_not_evidence_for_freezing() -> None:
    turns = ("완독 수 기준으로 보여 주세요",)
    evidence = _evidence(
        **{"book_query.freeze": Evidence(turn=0, quote="완독 수 기준")}
    )

    report = validate_brief(brief(evidence=evidence), context(*turns))

    assert any(
        v.path == "$brief.book_query.freeze"
        and v.rule == RuleId.BRIEF_EVIDENCE_MISMATCH
        for v in report.violations
    )


def test_common_written_formats_are_accepted() -> None:
    turns = ("참여는 12월 1일부터 14일까지, 발표는 2026.12.18, 1,000명 추첨",)
    evidence = _evidence(
        period=Evidence(turn=0, quote="12월 1일부터 14일까지"),
        announce_date=Evidence(turn=0, quote="2026.12.18"),
        **{"prizes[0].winners": Evidence(turn=0, quote="1,000명")},
    )
    prizes = [
        {"name": "북클럽 1개월 이용권", "winners": 1000, "condition": "완독 인증 댓글"}
    ]

    report = validate_brief(
        brief(evidence=evidence, prizes=prizes),
        context(*turns, GOLDEN["request"]),
    )

    assert {v.path for v in report.violations} <= {
        "$brief.book_query.limit",
        "$brief.book_query.metric",
        "$brief.book_query.genre",
        "$brief.book_query.year",
        "$brief.book_query.freeze",
        "$brief.book_query.freeze_date",
        "$brief.prizes[0].name",
        "$brief.prizes[0].condition",
    }


def test_title_cannot_carry_facts_missing_from_the_brief() -> None:
    report = validate_brief(brief(title="아이패드 777명 증정! 3월 3일 마감"), context())

    [violation] = report.violations
    assert violation.rule == RuleId.FACT_LITERAL_UNSUPPORTED
    assert violation.path == "$brief.title"
