from src.domain.model.brief import BookQuery
from src.domain.model.catalog import DataSource, Metric
from src.infrastructure.sqlite_books import SqliteBookCatalog


def test_serial_ranking_is_ordered_by_recommendations() -> None:
    books = SqliteBookCatalog().query(
        BookQuery(source=DataSource.SERIAL_RANKING, limit=100)
    )

    assert len(books) == 100
    assert [b.rank for b in books] == list(range(1, 101))
    assert len({b.title for b in books}) == 100


def test_most_read_filters_by_genre_and_year() -> None:
    catalog = SqliteBookCatalog()
    query = BookQuery(
        source=DataSource.MOST_READ,
        genre="소설",
        metric=Metric.COMPLETIONS,
        year=2026,
        limit=10,
    )

    first, again = catalog.query(query), catalog.query(query)
    other_year = catalog.query(
        BookQuery(source=DataSource.MOST_READ, genre="소설", year=2025, limit=10)
    )

    assert len(first) == 10 and first == again
    assert first != other_year


def test_limit_beyond_the_rows_returns_what_exists() -> None:
    books = SqliteBookCatalog().query(
        BookQuery(source=DataSource.SERIAL_RANKING, genre="무협", limit=100)
    )

    assert len(books) == 30
