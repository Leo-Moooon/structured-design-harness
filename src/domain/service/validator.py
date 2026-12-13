"""검증기. 모든 층을 검사하고 위반을 층 순서로 정렬해 돌려준다."""

import datetime as dt

from msgspec import Struct

from src.domain.model.brief import Brief
from src.domain.model.page import EventPage
from src.domain.model.spec import EventSpec
from src.domain.model.violation import Question, Violation
from src.domain.service.brief_check import check_brief
from src.domain.service.catalog_check import check_catalog
from src.domain.service.fact_check import check_facts
from src.domain.service.invariant import check_invariants
from src.domain.service.spec_check import check_spec


class Context(Struct, frozen=True, kw_only=True):
    spec: EventSpec
    turns: list[str]
    today: dt.date


class BriefReport(Struct, frozen=True, kw_only=True):
    violations: list[Violation]
    questions: list[Question]

    @property
    def ready(self) -> bool:
        return not self.violations and not self.questions


def validate_brief(brief: Brief, ctx: Context) -> BriefReport:
    violations, questions = check_brief(brief, ctx.spec, ctx.turns, ctx.today)
    return BriefReport(violations=sort_violations(violations), questions=questions)


def validate_page(page: EventPage, brief: Brief, ctx: Context) -> list[Violation]:
    brief_report = validate_brief(brief, ctx)
    violations = [
        *check_spec(page, brief, ctx.spec),
        *check_invariants(page, brief),
        *check_catalog(page, brief),
        *check_facts(page, brief, ctx.today, brief_report.ready),
    ]
    return sort_violations(violations)


def sort_violations(violations: list[Violation]) -> list[Violation]:
    return sorted(violations, key=lambda v: v.layer)
