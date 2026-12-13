import importlib.util
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from src.api.http.app import create_app
from tests.builders import GOLDEN, harness

HOOK = Path(__file__).resolve().parents[2] / "tools/hooks/record_message.py"
spec = importlib.util.spec_from_file_location("record_message", HOOK)
assert spec is not None and spec.loader is not None
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)


def _requester(client: TestClient) -> Any:
    def call(path: str, body: dict[str, Any] | None) -> dict[str, Any]:
        response = client.post(
            path, json=body or {}, headers={"X-SDH-Actor": "requester"}
        )
        data = response.json()
        if response.status_code >= 400:
            raise RuntimeError(data.get("error", data))
        return dict(data)

    return call


def test_hook_opens_the_session_then_records_turns_and_approval(tmp_path: Path) -> None:
    h = harness(tmp_path / "sessions")
    call = _requester(TestClient(create_app(h)))
    state = tmp_path / "hook.json"

    first = hook.handle(
        {"session_id": "c1", "prompt": f"/event-page {GOLDEN['request']}"}, call, state
    )
    sid = first.split()[1].rstrip(",")
    h.validate_brief(sid, GOLDEN["brief"])
    h.validate_page(sid, GOLDEN["page"])
    second = hook.handle({"session_id": "c1", "prompt": "좋아요"}, call, state)
    approved = hook.handle({"session_id": "c1", "prompt": "승인"}, call, state)

    turns = h.session(sid)["turns"]
    assert first.startswith(f"[세션 {sid}, 턴 0]")
    assert turns[0]["text"] == GOLDEN["request"]
    assert second.startswith(f"[세션 {sid}, 턴 1]")
    assert "세션이 닫혔습니다" in approved
    assert [t["actor"] for t in turns] == ["requester"] * 3
    assert h.session(sid)["reviews"][0]["actor"] == "requester"


def test_hook_reports_a_refused_approval_without_blocking(tmp_path: Path) -> None:
    h = harness(tmp_path / "sessions")
    call = _requester(TestClient(create_app(h)))
    state = tmp_path / "hook.json"

    hook.handle(
        {"session_id": "c2", "prompt": f"/event-page {GOLDEN['request']}"}, call, state
    )
    refused = hook.handle({"session_id": "c2", "prompt": "승인"}, call, state)

    assert (
        "승인하지 못했습니다" in refused and "승인할 디자인 파일이 없습니다" in refused
    )


def test_hook_ignores_conversations_not_started_with_the_command(
    tmp_path: Path,
) -> None:
    h = harness(tmp_path / "sessions")
    call = _requester(TestClient(create_app(h)))
    state = tmp_path / "hook.json"

    ignored = hook.handle(
        {"session_id": "c3", "prompt": "회의록 요약해 줘"}, call, state
    )
    later = hook.handle({"session_id": "c3", "prompt": "승인"}, call, state)

    assert ignored is None and later is None
    assert not state.exists()
