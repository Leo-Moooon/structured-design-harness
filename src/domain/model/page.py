"""애그리거트 루트 EventPage와 그 섹션."""

import enum
from typing import Annotated

from msgspec import Meta

from src.domain.model.base import DomainModel
from src.domain.model.catalog import EventType
from src.domain.model.component import (
    Button,
    Heading,
    Hero,
    InfoList,
    LinkBanner,
    NonEmptyStr,
    Notice,
    PrizeCard,
    RankFeature,
    RankGrid,
    RankList,
)
from src.domain.model.token import ColorToken

Block = (
    Button
    | RankFeature
    | RankGrid
    | RankList
    | LinkBanner
    | PrizeCard
    | InfoList
    | Notice
)


class SectionRole(enum.StrEnum):
    """섹션이 페이지에서 맡는 역할. 유형별 스펙이 역할의 순서와 쓸 수 있는 블록을 정한다."""

    RANKING = enum.auto()
    EVENT = enum.auto()
    NOTICE = enum.auto()
    BANNER = enum.auto()


class Section(DomainModel, frozen=True):
    role: SectionRole
    background: ColorToken
    blocks: Annotated[list[Block], Meta(min_length=1)]
    heading: Heading | None = None


class EventPage(DomainModel, frozen=True):
    event_type: EventType
    title: NonEmptyStr
    hero: Hero
    sections: Annotated[list[Section], Meta(min_length=1)]
