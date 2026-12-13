"""디자인 파일이 참조할 수 있는 동작과 데이터 소스의 목록."""

import enum

from msgspec import Struct


class EventType(enum.StrEnum):
    RANKING_WITH_PARTICIPATION = "ranking_with_participation"


class Action(enum.StrEnum):
    """버튼과 배너가 부를 수 있는 동작. FE가 소유한다."""

    LINK = enum.auto()
    SCROLL_TO = enum.auto()
    JOIN_EVENT = enum.auto()
    SHARE = enum.auto()


class DataSource(enum.StrEnum):
    MOST_READ = enum.auto()
    SERIAL_RANKING = enum.auto()


class Metric(enum.StrEnum):
    COMPLETIONS = enum.auto()
    VIEWS = enum.auto()
    RECOMMENDATIONS = enum.auto()


class Freeze(enum.StrEnum):
    """순위를 어느 시점의 값으로 보여 줄지."""

    AT_DATE = enum.auto()
    LIVE = enum.auto()


class SourceRule(Struct, frozen=True, kw_only=True):
    metrics: frozenset[Metric]
    genres: frozenset[str]
    max_limit: int


SOURCE_RULES: dict[DataSource, SourceRule] = {
    DataSource.MOST_READ: SourceRule(
        metrics=frozenset({Metric.COMPLETIONS, Metric.VIEWS}),
        genres=frozenset({"소설", "에세이", "경제경영", "자기계발", "인문"}),
        max_limit=100,
    ),
    DataSource.SERIAL_RANKING: SourceRule(
        metrics=frozenset({Metric.COMPLETIONS, Metric.VIEWS, Metric.RECOMMENDATIONS}),
        genres=frozenset({"로맨스", "판타지", "무협", "미스터리"}),
        max_limit=100,
    ),
}

METRIC_WORDS: dict[Metric, tuple[str, ...]] = {
    Metric.COMPLETIONS: ("완독",),
    Metric.VIEWS: ("열람", "조회"),
    Metric.RECOMMENDATIONS: ("추천", "투표"),
}

FREEZE_WORDS: dict[Freeze, tuple[str, ...]] = {
    Freeze.AT_DATE: ("고정", "시점"),
    Freeze.LIVE: ("실시간",),
}
