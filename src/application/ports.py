"""usecase가 기대는 바깥 구현의 경계."""

from typing import Any, Protocol

from src.application.session import SessionState
from src.domain.model.book import BookItem
from src.domain.model.brief import BookQuery, Brief
from src.domain.model.catalog import EventType
from src.domain.model.page import EventPage
from src.domain.model.spec import EventSpec


class SessionRepository(Protocol):
    def create(self, state: SessionState) -> None: ...

    def load(self, session_id: str) -> SessionState: ...

    def save(self, state: SessionState) -> None: ...

    def append_trace(self, session_id: str, record: dict[str, Any]) -> None: ...

    def read_trace(self, session_id: str) -> list[dict[str, Any]]: ...

    def write_artifact(self, session_id: str, name: str, content: str) -> str: ...

    def save_checkpoint(
        self, session_id: str, version: str, checkpoint: dict[str, Any]
    ) -> None: ...

    def load_checkpoint(
        self, session_id: str, version: str
    ) -> dict[str, Any] | None: ...


class SpecRepository(Protocol):
    def get(self, event_type: EventType) -> EventSpec: ...

    def golden(self, event_type: EventType) -> dict[str, Any]: ...


class BookCatalog(Protocol):
    def query(self, query: BookQuery) -> list[BookItem]: ...


class PageRenderer(Protocol):
    def render(self, page: EventPage, brief: Brief, books: list[BookItem]) -> str: ...
