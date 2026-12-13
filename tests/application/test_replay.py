import json
from pathlib import Path
from typing import Any

import msgspec

from src.application.ports import BookCatalog
from src.application.usecases.harness import AGENT, Caller, Harness
from src.application.usecases.replay import (
    Clock,
    ReplayReport,
    ReplayStep,
    SnapshotCatalog,
    replay,
)
from src.domain.model.book import BookItem
from src.domain.model.brief import BookQuery
from src.infrastructure.sqlite_books import SqliteBookCatalog
from src.infrastructure.file_repository import FileSessionRepository
from src.infrastructure.html_renderer import HtmlRenderer
from src.infrastructure.spec_files import SpecFiles
from tests.builders import GOLDEN, harness


class _EmptyCatalog:
    def query(self, query: BookQuery) -> list[BookItem]:
        return []


def _recorded_session(root: Path) -> tuple[FileSessionRepository, str]:
    h = harness(root)
    sid = h.start_session(GOLDEN["request"]).session_id
    h.describe_spec(sid, "ranking_with_participation")
    h.validate_brief(sid, GOLDEN["brief"])
    h.validate_page(sid, GOLDEN["page"])
    h.apply_patch(
        sid,
        [{"target": "page", "op": "remove", "path": "/sections/2"}],
        ["page:/sections/2"],
    )
    h.apply_patch(
        sid,
        [
            {
                "target": "page",
                "op": "replace",
                "path": "/title",
                "value": "에세이 완독 결산",
            }
        ],
        ["page:/title"],
    )
    h.record_rejected(sid, "apply_patch", AGENT, {"scope": [1]}, [{"msg": "형식 오류"}])
    h.resolve_data(sid)
    h.render_preview(sid)
    h.approve_page(sid)
    return FileSessionRepository(root), sid


def _replay(
    root: Path,
    records: list[dict[str, Any]],
    repo: FileSessionRepository,
    sid: str,
    fallback: BookCatalog,
) -> ReplayReport:
    def build(clock: Clock, catalog: SnapshotCatalog) -> Harness:
        return Harness(
            FileSessionRepository(root / "replay"),
            SpecFiles(),
            catalog,
            HtmlRenderer(),
            clock,
        )

    def snapshot_of(version: str) -> list[BookItem] | None:
        doc = repo.load_checkpoint(sid, version) or {}
        data = doc.get("data_snapshot")
        return None if data is None else msgspec.convert(data, list[BookItem])

    return replay(records, build, fallback, snapshot_of)


def test_trace_replays_to_the_same_judgments_and_state_versions(tmp_path: Path) -> None:
    repo, sid = _recorded_session(tmp_path / "rec")
    records = repo.read_trace(sid)

    report = _replay(tmp_path, records, repo, sid, _EmptyCatalog())

    assert report.identical
    assert all(s.same_state for s in report.steps)
    assert len(report.steps) == len(records) == 10


def test_tampered_record_is_reported(tmp_path: Path) -> None:
    repo, sid = _recorded_session(tmp_path / "rec")
    records = repo.read_trace(sid)
    records[3] = json.loads(json.dumps(records[3]))
    records[3]["output"]["ok"] = False

    report = _replay(tmp_path, records, repo, sid, SqliteBookCatalog())

    assert not report.identical
    assert [s.index for s in report.steps if not s.same_output] == [3]


def test_rules_version_pins_spec_content_and_rule_code(tmp_path: Path) -> None:
    repo, sid = _recorded_session(tmp_path / "rec")

    version = repo.read_trace(sid)[-1]["rules_version"]

    assert version.startswith("ranking_with_participation@1+spec.")
    assert "+code." in version


def test_checkpoint_is_stored_for_every_state(tmp_path: Path) -> None:
    repo, sid = _recorded_session(tmp_path / "rec")
    versions = {r["state_version"] for r in repo.read_trace(sid)}

    assert all(repo.load_checkpoint(sid, v) is not None for v in versions)
    assert Caller(actor="agent") == AGENT


def test_fields_added_to_outputs_later_do_not_count_as_changes(tmp_path: Path) -> None:
    repo, sid = _recorded_session(tmp_path / "rec")
    records = repo.read_trace(sid)
    for record in records:
        if record["tool"] == "validate_page":
            del record["output"]["version"]

    report = _replay(tmp_path, records, repo, sid, SqliteBookCatalog())

    assert report.identical


def _recorded_under_older_rules(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """기록 뒤에 스펙 내용이 바뀐 것처럼 만든다. 규칙 버전과 규칙 조회 결과만 예전 값이다."""
    older = json.loads(json.dumps(records))
    for record in older:
        if record.get("rules_version"):
            record["rules_version"] = "ranking_with_participation@1+spec.old+code.old"
        if record["tool"] == "describe_spec":
            record["output"]["spec"]["playbook"] = ["예전 플레이북"]
    return older


def test_rule_change_is_told_apart_from_a_changed_verdict(tmp_path: Path) -> None:
    repo, sid = _recorded_session(tmp_path / "rec")
    records = _recorded_under_older_rules(repo.read_trace(sid))

    report = _replay(tmp_path, records, repo, sid, SqliteBookCatalog())

    assert not report.identical
    assert report.rules_changed
    assert report.same_verdicts


def test_changed_verdict_is_still_reported_after_a_rule_change(tmp_path: Path) -> None:
    repo, sid = _recorded_session(tmp_path / "rec")
    records = _recorded_under_older_rules(repo.read_trace(sid))
    page_check = next(r for r in records if r["tool"] == "validate_page")
    page_check["output"]["ok"] = False

    report = _replay(tmp_path, records, repo, sid, SqliteBookCatalog())

    assert report.rules_changed
    assert not report.same_verdicts


def test_same_rules_with_a_different_state_version_is_not_reproduced() -> None:
    step = ReplayStep(
        index=0,
        tool="validate_page",
        same_output=True,
        same_state=False,
        same_rules=True,
    )

    report = ReplayReport(steps=[step])

    assert report.same_verdicts and not report.reproduced
