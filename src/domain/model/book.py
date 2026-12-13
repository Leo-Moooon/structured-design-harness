"""데이터 소스가 채워 주는 도서 목록의 한 줄. cover_id가 없으면 표지 누락, edition_of는 같은 작품의 판본 묶음 ID다."""

from msgspec import Struct


class BookItem(Struct, frozen=True, kw_only=True):
    rank: int
    title: str
    author: str
    cover_hue: int
    cover_id: str | None = None
    edition_of: str | None = None
