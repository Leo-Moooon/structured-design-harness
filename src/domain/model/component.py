"""이벤트 페이지를 이루는 컴포넌트. 속성은 토큰, 레이아웃 어휘, 브리프 참조로만 채운다.

자유 문구 안에서는 `{{announce_date}}`처럼 브리프 칸을 끼워 넣을 수 있다.
"""

import enum
from typing import Annotated

from msgspec import Meta

from src.domain.model.base import DomainModel
from src.domain.model.catalog import Action
from src.domain.model.token import Align, Emphasis, GradientToken, ListLayout

NonEmptyStr = Annotated[str, Meta(min_length=1)]
Rank = Annotated[int, Meta(ge=1, le=100)]


class BriefRef(DomainModel, frozen=True, rename={"path": "$brief"}):
    """브리프 칸의 참조. 사실 값은 디자인 파일에 직접 쓰지 않고 이것으로 가리킨다."""

    path: NonEmptyStr


class Heading(DomainModel, frozen=True):
    title: NonEmptyStr
    subtitle: str | None = None
    eyebrow: str | None = None
    align: Align = Align.LEFT


class Hero(DomainModel, frozen=True):
    title: NonEmptyStr
    image: NonEmptyStr
    eyebrow: str | None = None
    subtitle: str | None = None


class ButtonVariant(enum.StrEnum):
    SOLID = enum.auto()
    INVERSE = enum.auto()


class Button(DomainModel, frozen=True, tag="button"):
    label: NonEmptyStr
    action: Action
    target: str | None = None
    variant: ButtonVariant = ButtonVariant.SOLID


class RankFeature(DomainModel, frozen=True, tag="rank_feature"):
    rank: Rank
    emphasis: Emphasis = Emphasis.STRONG
    blurb: str | None = None


class RankGrid(DomainModel, frozen=True, tag="rank_grid"):
    first_rank: Rank
    last_rank: Rank
    columns: Annotated[int, Meta(ge=2, le=3)] = 3


class RankList(DomainModel, frozen=True, tag="rank_list"):
    first_rank: Rank
    last_rank: Rank
    layout: ListLayout = ListLayout.COLLAPSE


class LinkBanner(DomainModel, frozen=True, tag="link_banner"):
    title: NonEmptyStr
    gradient: GradientToken
    action: Action
    target: str | None = None
    eyebrow: str | None = None


class PrizeCard(DomainModel, frozen=True, tag="prize_card"):
    prize: BriefRef
    image: str | None = None


class InfoItem(DomainModel, frozen=True):
    label: NonEmptyStr
    value: NonEmptyStr | BriefRef


class InfoList(DomainModel, frozen=True, tag="info_list"):
    items: Annotated[list[InfoItem], Meta(min_length=1)]


class NoticeGroup(DomainModel, frozen=True):
    title: NonEmptyStr
    lines: Annotated[list[NonEmptyStr], Meta(min_length=1)]


class Notice(DomainModel, frozen=True, tag="notice"):
    groups: Annotated[list[NoticeGroup], Meta(min_length=1)]
