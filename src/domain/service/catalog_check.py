"""카탈로그 검사: 버튼과 배너의 동작, 브리프의 데이터 조건, 조회 결과 스냅숏."""

from collections import Counter
from collections.abc import Iterator

from src.domain.model.book import BookItem
from src.domain.model.brief import BookQuery, Brief
from src.domain.model.catalog import SOURCE_RULES, Action
from src.domain.model.component import Button, LinkBanner
from src.domain.model.page import EventPage
from src.domain.model.violation import Layer, RuleId, Violation


def check_catalog(page: EventPage, brief: Brief) -> list[Violation]:
    return [*_check_actions(page), *_check_data_query(brief)]


def _check_actions(page: EventPage) -> Iterator[Violation]:
    roles = {str(section.role) for section in page.sections}
    for s_idx, section in enumerate(page.sections):
        for b_idx, block in enumerate(section.blocks):
            if not isinstance(block, Button | LinkBanner):
                continue
            path = f"$.sections[{s_idx}].blocks[{b_idx}].target"
            target = block.target or ""
            if block.action == Action.LINK and not target.startswith(("/", "https://")):
                yield _violation(
                    RuleId.ACTION_TARGET_INVALID,
                    path,
                    "link 동작에는 '/'나 'https://'로 시작하는 주소가 필요합니다.",
                    "연결할 주소가 브리프에 없으면 요청자에게 물어보세요.",
                )
            elif block.action == Action.SCROLL_TO and target not in roles:
                yield _violation(
                    RuleId.ACTION_TARGET_INVALID,
                    path,
                    f"scroll_to 대상 '{target}' 섹션이 페이지에 없습니다.",
                    f"페이지에 있는 섹션 역할 중 하나를 쓰세요: {', '.join(sorted(roles))}",
                )


def _check_data_query(brief: Brief) -> Iterator[Violation]:
    query = brief.book_query
    if query is None:
        return
    rule = SOURCE_RULES[query.source]
    if query.metric is not None and query.metric not in rule.metrics:
        yield _violation(
            RuleId.DATA_QUERY_NOT_ALLOWED,
            "$brief.book_query.metric",
            f"{query.source}는 {query.metric} 기준을 지원하지 않습니다.",
            f"지원하는 기준: {', '.join(sorted(rule.metrics))}",
        )
    if query.genre is not None and query.genre not in rule.genres:
        yield _violation(
            RuleId.DATA_QUERY_NOT_ALLOWED,
            "$brief.book_query.genre",
            f"{query.source}에 '{query.genre}' 분야가 없습니다.",
            f"지원하는 분야: {', '.join(sorted(rule.genres))}",
        )
    if query.limit > rule.max_limit:
        yield _violation(
            RuleId.DATA_QUERY_NOT_ALLOWED,
            "$brief.book_query.limit",
            f"{query.source}는 최대 {rule.max_limit}개까지 조회합니다.",
            f"limit를 {rule.max_limit} 이하로 하세요.",
        )


def check_snapshot(items: list[BookItem], query: BookQuery) -> list[Violation]:
    """조회 결과가 페이지에 그대로 쓸 만한지: 개수, 표지, 판본 중복."""
    violations: list[Violation] = []
    if len(items) < query.limit:
        violations.append(
            _violation(
                RuleId.SNAPSHOT_SHORT,
                "$data",
                f"조회 결과가 {len(items)}개로 요청한 {query.limit}개보다 적습니다. 빈 순위는 자리표시로 그려집니다.",
                "브리프의 book_query.limit를 줄일지 요청자에게 묻거나, 데이터 쪽에 확인하세요.",
            )
        )
    missing = [item.rank for item in items if not item.cover_id]
    if missing:
        violations.append(
            _violation(
                RuleId.SNAPSHOT_COVER_MISSING,
                "$data",
                f"표지가 없는 도서가 있습니다: {', '.join(map(str, missing))}위",
                "데이터 쪽에 표지 등록을 요청하세요. 디자인 파일로는 고칠 수 없습니다.",
            )
        )
    groups = Counter(item.edition_of or f"{item.title}|{item.author}" for item in items)
    doubled = [
        item.rank
        for item in items
        if groups[item.edition_of or f"{item.title}|{item.author}"] > 1
    ]
    if doubled:
        violations.append(
            _violation(
                RuleId.SNAPSHOT_DUPLICATE,
                "$data",
                f"같은 작품의 판본이 여러 순위에 있습니다: {', '.join(map(str, doubled))}위",
                "데이터 쪽에 판본 묶음 처리를 요청하세요. 디자인 파일로는 고칠 수 없습니다.",
            )
        )
    return violations


def _violation(rule: RuleId, path: str, message: str, hint: str) -> Violation:
    return Violation(
        rule=rule, layer=Layer.CATALOG, path=path, message=message, hint=hint
    )
