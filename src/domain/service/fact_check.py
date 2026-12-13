"""사실 검사: 브리프 참조가 사실 칸을 가리키고 풀리는지, 자유 문구의 날짜와 수가 브리프 값에서 나오는지."""

import datetime as dt
import re
from collections.abc import Iterator

import msgspec

from src.domain.model.brief import Brief
from src.domain.model.component import (
    BriefRef,
    Button,
    InfoList,
    LinkBanner,
    Notice,
    PrizeCard,
    RankFeature,
    RankGrid,
    RankList,
)
from src.domain.model.page import EventPage
from src.domain.model.violation import Layer, RuleId, Violation
from src.domain.service.claims import unsupported
from src.domain.service.refs import resolve, strip_templates, template_paths

_FACT_REF = re.compile(
    r"^(?:title|period(?:\.(?:start|end))?|announce_date|ship_date"
    r"|book_query\.(?:limit|metric|genre|year|freeze|freeze_date)"
    r"|prizes\[\d+\](?:\.(?:name|winners|condition))?)$"
)
_PRIZE_REF = re.compile(r"^prizes\[\d+\]$")


def check_facts(
    page: EventPage, brief: Brief, today: dt.date, brief_ready: bool
) -> list[Violation]:
    violations: list[Violation] = []
    if not brief_ready:
        violations.append(
            _violation(
                RuleId.BRIEF_NOT_READY,
                "$brief",
                "브리프에 근거 없는 값이나 답을 받지 못한 질문이 남아 있습니다.",
                "validate_brief의 위반과 질문을 먼저 해결하세요. 질문은 요청자에게 물어보세요.",
            )
        )
    doc = msgspec.to_builtins(brief)
    for path, ref, prize_only in _refs(page):
        valid = _PRIZE_REF if prize_only else _FACT_REF
        if not valid.match(ref):
            what = "경품 하나(prizes[i])" if prize_only else "사실 칸"
            violations.append(
                _violation(
                    RuleId.BRIEF_REF_INVALID,
                    path,
                    f"'{ref}'는 이 자리에서 참조할 수 있는 {what}이 아닙니다.",
                    "참조할 수 있는 칸: title, period, period.start, period.end, announce_date, "
                    "ship_date, book_query.(limit|metric|genre|year|freeze|freeze_date), "
                    "prizes[i], prizes[i].(name|winners|condition). 경품 카드는 prizes[i]만 가리킵니다.",
                )
            )
        elif resolve(doc, ref) in (None, "", []):
            violations.append(
                _violation(
                    RuleId.BRIEF_REF_UNRESOLVED,
                    path,
                    f"브리프 참조 '{ref}'가 비어 있거나 없는 칸입니다.",
                    "브리프에 있는 칸만 참조하세요. 값이 비어 있으면 요청자에게 물어보세요.",
                )
            )
    ranks = set(_rank_numbers(page))
    for path, text in _texts(page):
        claims = unsupported(strip_templates(text), brief, today, ranks)
        if claims:
            violations.append(
                _violation(
                    RuleId.FACT_LITERAL_UNSUPPORTED,
                    path,
                    f"문구의 다음 값이 브리프에 없습니다: {', '.join(claims)}",
                    "날짜, 인원 같은 사실은 {{브리프 칸}} 참조로 쓰고, 브리프에 없는 날짜, 시각, 수는 쓰지 마세요.",
                )
            )
    return violations


def _rank_numbers(page: EventPage) -> Iterator[int]:
    for section in page.sections:
        for block in section.blocks:
            if isinstance(block, RankFeature):
                yield block.rank
            elif isinstance(block, RankGrid | RankList):
                yield from (block.first_rank, block.last_rank)


def _texts(page: EventPage) -> Iterator[tuple[str, str]]:
    yield "$.title", page.title
    for name in ("title", "eyebrow", "subtitle"):
        value = getattr(page.hero, name)
        if value:
            yield f"$.hero.{name}", value
    for s_idx, section in enumerate(page.sections):
        base = f"$.sections[{s_idx}]"
        if section.heading is not None:
            for name in ("title", "subtitle", "eyebrow"):
                value = getattr(section.heading, name)
                if value:
                    yield f"{base}.heading.{name}", value
        for b_idx, block in enumerate(section.blocks):
            path = f"{base}.blocks[{b_idx}]"
            if isinstance(block, RankFeature) and block.blurb:
                yield f"{path}.blurb", block.blurb
            elif isinstance(block, Button):
                yield f"{path}.label", block.label
            elif isinstance(block, LinkBanner):
                yield f"{path}.title", block.title
                if block.eyebrow:
                    yield f"{path}.eyebrow", block.eyebrow
            elif isinstance(block, InfoList):
                for i_idx, item in enumerate(block.items):
                    yield f"{path}.items[{i_idx}].label", item.label
                    if isinstance(item.value, str):
                        yield f"{path}.items[{i_idx}].value", item.value
            elif isinstance(block, Notice):
                for g_idx, group in enumerate(block.groups):
                    yield f"{path}.groups[{g_idx}].title", group.title
                    for l_idx, line in enumerate(group.lines):
                        yield f"{path}.groups[{g_idx}].lines[{l_idx}]", line


def _refs(page: EventPage) -> Iterator[tuple[str, str, bool]]:
    for path, text in _texts(page):
        for ref in template_paths(text):
            yield path, ref, False
    for s_idx, section in enumerate(page.sections):
        for b_idx, block in enumerate(section.blocks):
            path = f"$.sections[{s_idx}].blocks[{b_idx}]"
            if isinstance(block, PrizeCard):
                yield f"{path}.prize", block.prize.path, True
            elif isinstance(block, InfoList):
                for i_idx, item in enumerate(block.items):
                    if isinstance(item.value, BriefRef):
                        yield f"{path}.items[{i_idx}].value", item.value.path, False


def _violation(rule: RuleId, path: str, message: str, hint: str) -> Violation:
    return Violation(rule=rule, layer=Layer.FACT, path=path, message=message, hint=hint)
