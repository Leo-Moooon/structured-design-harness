"""테스트에서 쓰는 작은 생성 함수. 값은 각 테스트가 직접 정한다."""

import datetime as dt
import json
from pathlib import Path
from typing import Any

import msgspec

from src.application.ports import BookCatalog, PageRenderer
from src.application.usecases.harness import Harness
from src.domain.model.brief import Brief
from src.domain.model.catalog import EventType
from src.domain.model.page import EventPage
from src.domain.model.spec import EventSpec
from src.domain.service.validator import Context
from src.infrastructure.sqlite_books import SqliteBookCatalog
from src.infrastructure.file_repository import FileSessionRepository
from src.infrastructure.html_renderer import HtmlRenderer
from src.infrastructure.spec_files import SpecFiles

TODAY = dt.date(2026, 12, 13)
GOLDEN = SpecFiles().golden(EventType.RANKING_WITH_PARTICIPATION)


def spec() -> EventSpec:
    return SpecFiles().get(EventType.RANKING_WITH_PARTICIPATION)


def brief(**changes: Any) -> Brief:
    doc = {**GOLDEN["brief"], **msgspec.to_builtins(changes)}
    return msgspec.json.decode(json.dumps(doc, ensure_ascii=False), type=Brief)


def page(doc: dict[str, Any] | None = None) -> EventPage:
    return msgspec.json.decode(
        json.dumps(doc or GOLDEN["page"], ensure_ascii=False), type=EventPage
    )


def page_doc() -> dict[str, Any]:
    return json.loads(json.dumps(GOLDEN["page"]))


def context(*turns: str) -> Context:
    return Context(spec=spec(), turns=list(turns) or [GOLDEN["request"]], today=TODAY)


def harness(
    root: Path, books: BookCatalog | None = None, renderer: PageRenderer | None = None
) -> Harness:
    return Harness(
        repo=FileSessionRepository(root),
        specs=SpecFiles(),
        books=books or SqliteBookCatalog(),
        renderer=renderer or HtmlRenderer(),
        now=lambda: dt.datetime(2026, 12, 13, 10, 0),
    )
