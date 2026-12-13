import json
from pathlib import Path

import pytest
from click.testing import CliRunner
from fastapi.testclient import TestClient

import src.__main__ as cli
from src.api.http.app import create_app
from tests.builders import GOLDEN, harness


def test_approve_and_trace_go_through_the_http_api(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    h = harness(tmp_path)
    sid = h.start_session(GOLDEN["request"]).session_id
    h.validate_brief(sid, GOLDEN["brief"])
    h.validate_page(sid, GOLDEN["page"])
    http = TestClient(create_app(h))
    monkeypatch.setattr(
        cli,
        "api_client",
        lambda _, actor="designer": TestClient(
            create_app(h), headers={"X-SDH-Actor": actor}
        ),
    )
    runner = CliRunner()

    approved = runner.invoke(cli.cmd, ["approve", sid])
    summary = runner.invoke(cli.cmd, ["trace", sid, "--summary"])
    raw = runner.invoke(cli.cmd, ["trace", sid])

    assert approved.exit_code == 0 and "승인했습니다" in approved.output
    assert "호출 4회" in summary.output
    assert len(raw.output.splitlines()) == 4
    assert http.get(f"/sessions/{sid}/trace").json()[-1]["actor"] == "requester"


def test_refused_approval_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    h = harness(tmp_path)
    sid = h.start_session(GOLDEN["request"]).session_id
    monkeypatch.setattr(
        cli,
        "api_client",
        lambda _, actor="designer": TestClient(
            create_app(h), headers={"X-SDH-Actor": actor}
        ),
    )

    result = CliRunner().invoke(cli.cmd, ["approve", sid])

    assert result.exit_code != 0 and "승인할 디자인 파일이 없습니다" in result.output


def _recorded(root: Path) -> str:
    h = harness(root)
    sid = h.start_session(GOLDEN["request"]).session_id
    h.validate_brief(sid, GOLDEN["brief"])
    h.validate_page(sid, GOLDEN["page"])
    return sid


def test_replay_reproduces_a_session_by_id_or_folder(tmp_path: Path) -> None:
    root = tmp_path / "sessions"
    sid = _recorded(root)
    runner = CliRunner()

    by_id = runner.invoke(cli.cmd, ["--data-dir", str(root), "replay", sid])
    by_folder = runner.invoke(cli.cmd, ["replay", str(root / sid)])

    assert by_id.exit_code == 0 and "재현됐습니다" in by_id.output
    assert by_folder.exit_code == 0 and "재현됐습니다" in by_folder.output


def test_replay_fails_when_a_recorded_verdict_no_longer_holds(tmp_path: Path) -> None:
    root = tmp_path / "sessions"
    sid = _recorded(root)
    path = root / sid / "trace.jsonl"
    records = [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
    ]
    target = next(
        r for r in records if isinstance(r["output"], dict) and "ok" in r["output"]
    )
    target["output"]["ok"] = not target["output"]["ok"]
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records),
        encoding="utf-8",
    )

    result = CliRunner().invoke(cli.cmd, ["--data-dir", str(root), "replay", sid])

    assert result.exit_code == 1 and "재현되지 않았습니다" in result.output


def test_replay_reports_an_unknown_session(tmp_path: Path) -> None:
    result = CliRunner().invoke(
        cli.cmd, ["--data-dir", str(tmp_path), "replay", "nope"]
    )

    assert result.exit_code != 0 and "추적 로그가 없습니다" in result.output
