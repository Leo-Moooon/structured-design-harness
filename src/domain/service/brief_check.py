"""브리프 검사. 사실 값마다 근거 구간이 원문에 있고, 값이 그 구간에서 나오는지 본다."""

import datetime as dt
import re
from typing import Any

import msgspec

from src.domain.model.brief import Brief, DateRange, fact_values
from src.domain.model.catalog import FREEZE_WORDS, METRIC_WORDS, Freeze, Metric
from src.domain.model.spec import EventSpec
from src.domain.model.violation import Layer, Question, RuleId, Violation
from src.domain.service.claims import unsupported
from src.domain.service.normalize import extract, quote_in
from src.domain.service.refs import resolve


def check_brief(
    brief: Brief, spec: EventSpec, turns: list[str], today: dt.date
) -> tuple[list[Violation], list[Question]]:
    violations = [
        v
        for path, value in fact_values(brief)
        if not _is_empty(value)
        for v in _check_evidence(brief, path, value, turns, today)
    ]
    violations += _check_values(brief, today)
    return violations, _questions(brief, spec)


def _check_values(brief: Brief, today: dt.date) -> list[Violation]:
    violations: list[Violation] = []
    if brief.period is not None and brief.period.start > brief.period.end:
        violations.append(
            _violation(
                RuleId.BRIEF_VALUE_INVALID,
                "$brief.period",
                "참여 기간의 시작일이 종료일보다 늦습니다.",
                "근거 구절의 기간을 다시 옮기세요.",
            )
        )
    limit = {brief.book_query.limit} if brief.book_query else set()
    claims = unsupported(brief.title, brief, today, limit)
    if claims:
        violations.append(
            _violation(
                RuleId.FACT_LITERAL_UNSUPPORTED,
                "$brief.title",
                f"제목의 다음 값이 브리프의 사실 칸에 없습니다: {', '.join(claims)}",
                "제목에는 브리프의 사실 칸에 있는 값만 쓰세요. 제목은 근거 검사를 받지 않습니다.",
            )
        )
    return violations


def required_fields(brief: Brief, spec: EventSpec) -> list[str]:
    fields = list(spec.brief_required)
    if brief.prizes:
        fields += spec.brief_required_if_prizes
    if brief.book_query is not None and brief.book_query.freeze == Freeze.AT_DATE:
        fields += spec.brief_required_if_freeze_at_date
    return fields


def _questions(brief: Brief, spec: EventSpec) -> list[Question]:
    doc = msgspec.to_builtins(brief)
    questions: list[Question] = []
    asked: set[str] = set()
    for field in required_fields(brief, spec):
        if _is_empty(resolve(doc, field)):
            questions.append(_question(spec, field, "필수 칸이 비어 있습니다."))
            asked.add(field)
    for field in brief.inferred:
        if field not in asked and not _is_empty(resolve(doc, field)):
            questions.append(
                _question(spec, field, "근거 없이 추론한 값이라 확인이 필요합니다.")
            )
    return questions


def _question(spec: EventSpec, field: str, reason: str) -> Question:
    text = spec.questions.get(field, f"'{field}' 값을 알려 주세요.")
    return Question(field=field, question=text, reason=reason)


def _check_evidence(
    brief: Brief, path: str, value: Any, turns: list[str], today: dt.date
) -> list[Violation]:
    evidence = brief.evidence.get(path)
    where = f"$brief.{path}"
    if evidence is None:
        if path in brief.inferred:
            return []
        return [
            _violation(
                RuleId.BRIEF_MISSING_EVIDENCE,
                where,
                f"'{path}' 값에 원문 근거가 없습니다.",
                f"evidence['{path}']에 근거가 된 턴 번호와 원문 구절을 넣으세요. "
                f"원문에 없는 값이면 inferred에 '{path}'를 넣고 요청자에게 물어보세요.",
            )
        ]
    if evidence.turn >= len(turns) or not quote_in(
        evidence.quote, turns[evidence.turn]
    ):
        return [
            _violation(
                RuleId.BRIEF_EVIDENCE_NOT_FOUND,
                where,
                f"'{path}'의 근거 구절이 {evidence.turn}번 턴의 요청자 원문에 없습니다.",
                "요청자 메시지의 구절을 고치거나 자르지 말고 그대로 옮기세요.",
            )
        ]
    if not _supports(path, value, evidence.quote, today):
        return [
            _violation(
                RuleId.BRIEF_EVIDENCE_MISMATCH,
                where,
                f"'{path}' 값이 근거 구절 '{evidence.quote}'에서 나오지 않습니다.",
                "근거 구절에 적힌 값으로 고치거나, 맞는 구절을 근거로 다시 고르세요.",
            )
        ]
    return []


def _supports(path: str, value: Any, quote: str, today: dt.date) -> bool:
    """값이 구절을 정규화한 결과와 같은지. 날짜는 연도까지, 인원은 '명'이 붙은 수만 본다."""
    found = extract(quote, today)
    if isinstance(value, DateRange):
        return (value.start, value.end) in found.ranges
    if isinstance(value, dt.date):
        return value in found.dates
    if isinstance(value, Metric):
        return any(word in quote for word in METRIC_WORDS[value])
    if isinstance(value, Freeze):
        if any(word in quote for word in FREEZE_WORDS[value]):
            return True
        return value == Freeze.AT_DATE and bool(found.dates) and "기준" in quote
    if isinstance(value, int):
        if path.endswith(".year"):
            return value in found.years or (value == today.year and "올해" in quote)
        if path.endswith(".winners"):
            return value in found.counts
        return value in found.numbers
    return _norm(str(value)) in _norm(quote)


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _is_empty(value: Any) -> bool:
    return value is None or value == "" or value == []


def _violation(rule: RuleId, path: str, message: str, hint: str) -> Violation:
    return Violation(rule=rule, layer=Layer.FACT, path=path, message=message, hint=hint)
