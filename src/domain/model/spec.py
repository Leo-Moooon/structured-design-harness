"""이벤트 유형별 스펙. 선언 파일에서 읽는다."""

import enum

from src.domain.model.base import DomainModel
from src.domain.model.catalog import EventType
from src.domain.model.page import SectionRole


class Requirement(enum.StrEnum):
    ALWAYS = enum.auto()
    IF_PRIZES = enum.auto()
    OPTIONAL = enum.auto()


class SectionRule(DomainModel, frozen=True):
    role: SectionRole
    requirement: Requirement
    blocks: list[str]
    layout_note: str | None = None


class EventSpec(DomainModel, frozen=True):
    event_type: EventType
    version: str
    description: str
    sections: list[SectionRule]
    brief_required: list[str]
    brief_required_if_prizes: list[str]
    brief_required_if_freeze_at_date: list[str]
    questions: dict[str, str]
    playbook: list[str]
