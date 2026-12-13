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
