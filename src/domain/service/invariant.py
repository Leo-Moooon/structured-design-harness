"""유형과 무관하게 페이지 전체에서 어기면 안 되는 규칙."""

import re
from collections import Counter
from collections.abc import Iterator

from src.domain.model.brief import Brief
from src.domain.model.component import (
    Button,
    ButtonVariant,
    InfoList,
    Notice,
    PrizeCard,
    RankFeature,
    RankGrid,
    RankList,
)
from src.domain.model.page import Block, EventPage, SectionRole
from src.domain.model.token import Tone
from src.domain.model.violation import Layer, RuleId, Violation

REQUIRED_PRIZE_INFO_LABELS = ("참여 기간", "당첨자 발표")

_BUTTON_FOR_TONE = {Tone.LIGHT: ButtonVariant.SOLID, Tone.DARK: ButtonVariant.INVERSE}
_PRIZE_REF = re.compile(r"^prizes\[(\d+)\]$")


def check_invariants(page: EventPage, brief: Brief) -> list[Violation]:
    return [
        *_check_prize_rules(page, brief),
        *_check_ranks(page, brief),
        *_check_button_tone(page),
    ]


def _blocks(page: EventPage) -> Iterator[tuple[str, Block]]:
    for s_idx, section in enumerate(page.sections):
        for b_idx, block in enumerate(section.blocks):
            yield f"$.sections[{s_idx}].blocks[{b_idx}]", block


def _section_blocks_path(page: EventPage, role: SectionRole) -> str:
    for s_idx, section in enumerate(page.sections):
        if section.role == role:
            return f"$.sections[{s_idx}].blocks"
    return "$.sections"


def _check_prize_rules(page: EventPage, brief: Brief) -> Iterator[Violation]:
    if not brief.prizes:
        return
    blocks = list(_blocks(page))

    infos = [(path, b) for path, b in blocks if isinstance(b, InfoList)]
    labels = {item.label for _, b in infos for item in b.items}
    missing = [label for label in REQUIRED_PRIZE_INFO_LABELS if label not in labels]
    if missing:
        yield _violation(
            RuleId.PRIZE_REQUIRES_PARTICIPATION_INFO,
            f"{infos[0][0]}.items"
            if infos
            else _section_blocks_path(page, SectionRole.EVENT),
            f"경품이 있는 페이지에 참여 안내 항목이 없습니다: {', '.join(missing)}",
            "info_list에 빠진 라벨의 항목을 추가하고, 값은 브리프 칸을 참조하세요"
            ' (예: {"$brief": "announce_date"}).',
        )

    notices = [(path, b) for path, b in blocks if isinstance(b, Notice)]
    if not notices:
        yield _violation(
            RuleId.PRIZE_REQUIRES_NOTICE,
            "$.sections",
            "경품이 있는 페이지에 유의사항이 없습니다.",
            "notice 역할의 섹션에 notice 블록을 두세요. 유의사항은 지울 수 없고, 길면 줄이거나 접을 수 있습니다.",
        )

    counts: Counter[int] = Counter()
    for _, block in blocks:
        if isinstance(block, PrizeCard):
            match = _PRIZE_REF.match(block.prize.path)
            if match:
                counts[int(match.group(1))] += 1
    for idx, prize in enumerate(brief.prizes):
        if counts[idx] != 1:
            yield _violation(
                RuleId.PRIZE_CARD_PER_PRIZE,
                _section_blocks_path(page, SectionRole.EVENT),
                f"브리프의 경품 '{prize.name}'(prizes[{idx}])을 가리키는 경품 카드가 "
                f"{counts[idx]}개입니다. 경품마다 카드가 하나씩 있어야 합니다.",
                f'event 섹션에 {{"type": "prize_card", "prize": {{"$brief": "prizes[{idx}]"}}}}를 하나만 두세요.',
            )

    if notices:
        notice_path, notice = notices[0]
        lines = [
            line for n in (b for _, b in notices) for g in n.groups for line in g.lines
        ]
        for idx, prize in enumerate(brief.prizes):
            token = f"{{{{prizes[{idx}].name}}}}"
            if not any(token in line for line in lines):
                yield _violation(
                    RuleId.NOTICE_ITEM_PER_PRIZE,
                    f"{notice_path}.groups[{len(notice.groups) - 1}].lines",
                    f"유의사항에 경품 '{prize.name}'의 안내 항목이 없습니다.",
                    f"유의사항 줄에 {token}를 넣은 안내를 추가하세요. 날짜나 숫자는 직접 쓰지 말고 브리프 칸을 참조하세요.",
                )


def _rank_blocks(page: EventPage) -> Iterator[tuple[str, int, int]]:
    for path, block in _blocks(page):
        if isinstance(block, RankFeature):
            yield path, block.rank, block.rank
        elif isinstance(block, RankGrid | RankList):
            yield path, block.first_rank, block.last_rank


def _check_ranks(page: EventPage, brief: Brief) -> Iterator[Violation]:
    if brief.book_query is None:
        return
    limit = brief.book_query.limit
    counts: Counter[int] = Counter()
    for path, first, last in _rank_blocks(page):
        if first > last:
            yield _violation(
                RuleId.RANK_RANGE_INVALID,
                path,
                f"순위 범위가 거꾸로입니다: {first}~{last}",
                "first_rank가 last_rank보다 작거나 같게 하세요.",
            )
            continue
        counts.update(range(first, last + 1))
    missing = [r for r in range(1, limit + 1) if counts[r] == 0]
    doubled = sorted(r for r, c in counts.items() if c > 1)
    beyond = sorted(r for r in counts if r > limit)
    if missing or doubled or beyond:
        problems = []
        if missing:
            problems.append(f"빠진 순위 {_ranges(missing)}")
        if doubled:
            problems.append(f"겹친 순위 {_ranges(doubled)}")
        if beyond:
            problems.append(f"목록 길이({limit}) 밖 순위 {_ranges(beyond)}")
        yield _violation(
            RuleId.RANKS_COVER_QUERY,
            _section_blocks_path(page, SectionRole.RANKING),
            f"순위 블록이 1~{limit}위를 한 번씩 덮지 않습니다: {', '.join(problems)}",
            "rank_feature, rank_grid, rank_list의 순위 범위가 1위부터 목록 길이까지 빈틈과 겹침 없이 이어지게 하세요.",
        )


def _ranges(values: list[int]) -> str:
    parts: list[str] = []
    start = prev = values[0]
    for value in values[1:]:
        if value == prev + 1:
            prev = value
            continue
        parts.append(f"{start}" if start == prev else f"{start}~{prev}")
        start = prev = value
    parts.append(f"{start}" if start == prev else f"{start}~{prev}")
    return ", ".join(parts)


def _check_button_tone(page: EventPage) -> Iterator[Violation]:
    for s_idx, section in enumerate(page.sections):
        expected = _BUTTON_FOR_TONE[section.background.tone]
        for b_idx, block in enumerate(section.blocks):
            if isinstance(block, Button) and block.variant != expected:
                yield _violation(
                    RuleId.BUTTON_TONE_MISMATCH,
                    f"$.sections[{s_idx}].blocks[{b_idx}]",
                    f"{section.background} 배경({section.background.tone})에 "
                    f"{block.variant} 버튼은 대비가 맞지 않습니다.",
                    f"variant를 {expected}로 바꾸세요.",
                )


def _violation(rule: RuleId, path: str, message: str, hint: str) -> Violation:
    return Violation(
        rule=rule, layer=Layer.INVARIANT, path=path, message=message, hint=hint
    )
