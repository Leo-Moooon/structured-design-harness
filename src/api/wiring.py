"""바깥 구현을 조립해 Harness를 만든다."""

import datetime as dt
import os
from pathlib import Path

from src.application.usecases.harness import Harness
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
