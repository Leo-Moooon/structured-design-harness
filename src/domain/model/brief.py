"""요청을 정해진 칸에 나눠 담은 브리프. 사실 값마다 원문 근거 구간을 가진다."""

import datetime as dt
from typing import Annotated, Any

from msgspec import Meta

from src.domain.model.base import DomainModel
from src.domain.model.catalog import DataSource, EventType, Freeze, Metric

NonEmptyStr = Annotated[str, Meta(min_length=1)]


class Evidence(DomainModel, frozen=True):
    turn: Annotated[int, Meta(ge=0)]
    quote: NonEmptyStr


class DateRange(DomainModel, frozen=True):
    start: dt.date
    end: dt.date


class Prize(DomainModel, frozen=True):
    name: NonEmptyStr
    winners: Annotated[int, Meta(ge=1)]
    condition: str | None = None


class BookQuery(DomainModel, frozen=True):
    source: DataSource
    limit: Annotated[int, Meta(ge=1, le=100)]
    metric: Metric | None = None
    genre: str | None = None
    year: int | None = None
    freeze: Freeze | None = None
    freeze_date: dt.date | None = None


class Brief(DomainModel, frozen=True):
    event_type: EventType
    title: NonEmptyStr
    book_query: BookQuery | None = None
    period: DateRange | None = None
    announce_date: dt.date | None = None
    ship_date: dt.date | None = None
    prizes: list[Prize] = []
    evidence: dict[str, Evidence] = {}
    inferred: list[str] = []


def fact_values(brief: Brief) -> list[tuple[str, Any]]:
    """근거가 필요한 사실 칸의 경로와 값. 분류 칸(유형, 데이터 소스)과 제목은 사실이 아니다."""
    facts: list[tuple[str, Any]] = []
    query = brief.book_query
    if query is not None:
        for name in ("limit", "metric", "genre", "year", "freeze", "freeze_date"):
            facts.append((f"book_query.{name}", getattr(query, name)))
    facts.append(("period", brief.period))
    facts.append(("announce_date", brief.announce_date))
    facts.append(("ship_date", brief.ship_date))
    for idx, prize in enumerate(brief.prizes):
        facts.append((f"prizes[{idx}].name", prize.name))
        facts.append((f"prizes[{idx}].winners", prize.winners))
        facts.append((f"prizes[{idx}].condition", prize.condition))
    return facts
