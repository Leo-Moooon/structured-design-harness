"""도서 데이터 소스. `data/books.sql`을 메모리 SQLite에 불러와 정해 둔 조회 패턴으로만 읽는다.

데이터 소스마다 조회 패턴(대상, 거르는 조건, 정렬 지표)을 하나씩 고정하고, 요청서의 데이터 조건은
파라미터로만 넘긴다. 임의 쿼리는 받지 않는다. 운영에서는 같은 패턴이 서비스의 DB나 조회 API로 간다.
고정 시점(`freeze_date`)은 기록만 하고 조회에는 쓰지 않는다. 시연 데이터에는 날짜별 통계가 없다.
"""

import sqlite3
import threading
from functools import cache
from pathlib import Path

from src.domain.model.book import BookItem
from src.domain.model.brief import BookQuery
from src.domain.model.catalog import DataSource, Metric

DEFAULT_SQL = Path(__file__).resolve().parents[2] / "data" / "books.sql"

# 정렬 지표는 열 이름으로 SQL에 들어가므로 허용 목록에서만 고른다.
_METRIC_COLUMN = {
    Metric.COMPLETIONS: "completions",
    Metric.VIEWS: "views",
    Metric.RECOMMENDATIONS: "recommendations",
}
_DEFAULT_METRIC = {
    DataSource.MOST_READ: Metric.COMPLETIONS,
    DataSource.SERIAL_RANKING: Metric.RECOMMENDATIONS,
}
_IS_SERIAL = {DataSource.MOST_READ: 0, DataSource.SERIAL_RANKING: 1}

_PATTERN = """
SELECT b.title, b.author, b.cover_hue, b.cover_id, b.edition_of
FROM books AS b
JOIN reading_stats AS s ON s.book_id = b.book_id
WHERE b.is_serial = :is_serial
  AND (:genre IS NULL OR b.genre = :genre)
  AND s.year = COALESCE(:year, (SELECT MAX(year) FROM reading_stats))
ORDER BY s.{metric} DESC, b.book_id
LIMIT :limit
"""


@cache
def _database(sql_path: Path) -> tuple[sqlite3.Connection, threading.Lock]:
    """파일 하나당 메모리 DB 하나를 프로세스 동안 함께 쓴다. 읽기 전용이다."""
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.executescript(sql_path.read_text(encoding="utf-8"))
    return db, threading.Lock()


class SqliteBookCatalog:
    def __init__(self, sql_path: Path = DEFAULT_SQL) -> None:
        self._db, self._lock = _database(sql_path)

    def query(self, query: BookQuery) -> list[BookItem]:
        metric = query.metric or _DEFAULT_METRIC[query.source]
        sql = _PATTERN.format(metric=_METRIC_COLUMN[metric])
        params = {
            "is_serial": _IS_SERIAL[query.source],
            "genre": query.genre,
            "year": query.year,
            "limit": query.limit,
        }
        with self._lock:
            rows = self._db.execute(sql, params).fetchall()
        return [
            BookItem(
                rank=rank,
                title=title,
                author=author,
                cover_hue=hue,
                cover_id=cover_id,
                edition_of=edition_of,
            )
            for rank, (title, author, hue, cover_id, edition_of) in enumerate(
                rows, start=1
            )
        ]
