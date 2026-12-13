"""세션 폴더의 추적 로그를 새 세션에 다시 돌려, 모든 호출의 판정과 상태 버전이 같은지 본다.

기록 뒤에 규칙(스펙 내용이나 검사 코드)이 바뀌었으면 규칙 버전과 상태 버전은 달라진다.
그때는 통과 여부와 위반만 비교해 "규칙 버전 다름, 판정 같음"으로 따로 알린다.

    poetry run python tools/replay_session.py examples/s1_request3/run1 examples/s4_request7/run1

데이터 스냅숏은 checkpoints/에서 읽고, 없으면 시연용 가상 도서 데이터로 다시 조회한다.
"""

import json
import sys
import tempfile
from pathlib import Path

import msgspec

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

# pylint: disable=wrong-import-position
from src.application.usecases.harness import Harness  # noqa: E402
from src.application.usecases.replay import (  # noqa: E402
    Clock,
    ReplayReport,
    SnapshotCatalog,
    replay,
)
from src.domain.model.book import BookItem  # noqa: E402
from src.infrastructure.sqlite_books import SqliteBookCatalog  # noqa: E402
from src.infrastructure.file_repository import FileSessionRepository  # noqa: E402
from src.infrastructure.html_renderer import HtmlRenderer  # noqa: E402
from src.infrastructure.spec_files import SpecFiles  # noqa: E402


def snapshots(folder: Path) -> dict[str, list[BookItem] | None]:
    out: dict[str, list[BookItem] | None] = {}
    for path in (folder / "checkpoints").glob("*.json"):
        doc = json.loads(path.read_text(encoding="utf-8"))
        data = doc.get("data_snapshot")
        out[path.stem] = None if data is None else msgspec.convert(data, list[BookItem])
    return out


def main() -> int:
    failed = 0
    for arg in sys.argv[1:]:
        folder = Path(arg)
        records = [
            json.loads(line)
            for line in (folder / "trace.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
            if line
        ]
        root = Path(tempfile.mkdtemp(prefix="sdh-replay-"))
        stored = snapshots(folder)

        def build(clock: Clock, catalog: SnapshotCatalog, root: Path = root) -> Harness:
            return Harness(
                FileSessionRepository(root), SpecFiles(), catalog, HtmlRenderer(), clock
            )

        report = replay(records, build, SqliteBookCatalog(), lambda v: stored.get(v))
        print(f"{arg}: 호출 {len(records)}개 재실행, {_describe(report)}")
        failed += not report.reproduced
    return 1 if failed else 0


def _describe(report: ReplayReport) -> str:
    states = sum(1 for s in report.steps if s.same_state is not None)
    if report.identical:
        return f"판정과 상태 버전 같음(상태 버전 비교 {states}개)"
    if report.rules_changed and report.same_verdicts:
        changed = next(s for s in report.steps if s.same_rules is False)
        return (
            "규칙 버전 다름, 통과 여부와 위반은 같음"
            f"\n  - 기록: {changed.recorded_rules}"
            f"\n  - 지금: {changed.current_rules}"
            "\n  - 상태 버전은 규칙 버전을 담고 있어 함께 달라짐"
        )
    diffs = [s for s in report.steps if not s.same_output or s.same_state is False]
    head = "규칙 버전 다름, 판정도 다름" if report.rules_changed else "판정 다름"
    return head + "".join(f"\n  - {s.index}번 {s.tool}" for s in diffs)


if __name__ == "__main__":
    sys.exit(main())
