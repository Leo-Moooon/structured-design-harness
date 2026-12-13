"""바깥 구현을 조립해 Harness를 만든다. 재실행용 하네스도 여기서 조립한다."""

import datetime as dt
import json
import os
import tempfile
from pathlib import Path

import msgspec

from src.application.usecases.harness import Harness
from src.application.usecases.replay import (
    Clock,
    ReplayReport,
    SnapshotCatalog,
    replay,
)
from src.domain.model.book import BookItem
from src.infrastructure.file_repository import FileSessionRepository
from src.infrastructure.html_renderer import HtmlRenderer
from src.infrastructure.spec_files import SpecFiles
from src.infrastructure.sqlite_books import SqliteBookCatalog

DEFAULT_DATA_DIR = Path(os.environ.get("SDH_DATA_DIR", "var/sessions"))


def build_harness(data_dir: Path = DEFAULT_DATA_DIR) -> Harness:
    return Harness(
        repo=FileSessionRepository(data_dir),
        specs=SpecFiles(),
        books=SqliteBookCatalog(),
        renderer=HtmlRenderer(),
        now=lambda: dt.datetime.now().astimezone(),
    )


def replay_folder(folder: Path) -> ReplayReport:
    """세션 폴더의 추적 로그를 임시 폴더의 새 하네스에 다시 돌린다. 원래 세션 폴더에는 쓰지 않는다.

    데이터 스냅숏은 checkpoints/에서 읽고, 없으면 도서 데이터 소스로 다시 조회한다.
    """
    records = [
        json.loads(line)
        for line in (folder / "trace.jsonl").read_text(encoding="utf-8").splitlines()
        if line
    ]
    stored = _snapshots(folder)
    with tempfile.TemporaryDirectory(prefix="sdh-replay-") as tmp:

        def build(clock: Clock, catalog: SnapshotCatalog) -> Harness:
            return Harness(
                repo=FileSessionRepository(Path(tmp)),
                specs=SpecFiles(),
                books=catalog,
                renderer=HtmlRenderer(),
                now=clock,
            )

        return replay(records, build, SqliteBookCatalog(), stored.get)


def _snapshots(folder: Path) -> dict[str, list[BookItem] | None]:
    out: dict[str, list[BookItem] | None] = {}
    for path in (folder / "checkpoints").glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8")).get("data_snapshot")
        out[path.stem] = None if data is None else msgspec.convert(data, list[BookItem])
    return out
