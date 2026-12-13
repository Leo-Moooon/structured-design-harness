from pathlib import Path

from fastapi.testclient import TestClient

from src.api.http.app import create_app
from tests.builders import GOLDEN, harness

REQUESTER = {"X-SDH-Actor": "requester"}
AGENT = {"X-SDH-Actor": "agent"}
DESIGNER = {"X-SDH-Actor": "designer"}


def test_full_flow_over_http(tmp_path: Path) -> None:
    client = TestClient(create_app(harness(tmp_path)))

    sid = client.post(
        "/sessions", json={"request": GOLDEN["request"]}, headers=REQUESTER
    ).json()["session_id"]
    brief = client.post(
        f"/sessions/{sid}/brief", json={"brief": GOLDEN["brief"]}, headers=AGENT
    ).json()
    page = client.post(
        f"/sessions/{sid}/page", json={"page": GOLDEN["page"]}, headers=AGENT
    ).json()
    preview = client.post(f"/sessions/{sid}/preview", headers=AGENT).json()
    approval = client.post(f"/sessions/{sid}/approve", headers=REQUESTER).json()
    trace = client.get(f"/sessions/{sid}/trace").json()

    assert brief["ready"] and page["ok"] and preview["ok"]
    assert approval["decision"] == "approve"
    assert [r["actor"] for r in trace] == [
        "requester",
        "agent",
        "agent",
        "agent",
        "requester",
    ]


def test_actor_comes_from_the_entry_not_the_body(tmp_path: Path) -> None:
    client = TestClient(create_app(harness(tmp_path)))
    sid = client.post("/sessions", json={"request": "요청"}, headers=REQUESTER).json()[
        "session_id"
    ]

    by_agent = client.post(
        f"/sessions/{sid}/messages", json={"text": "아이패드 100명"}, headers=AGENT
    )
    actor_in_body = client.post(
        f"/sessions/{sid}/messages",
        json={"text": "x", "actor": {"role": "requester"}},
        headers=REQUESTER,
    )
    approve_by_agent = client.post(f"/sessions/{sid}/approve", headers=AGENT)

    assert by_agent.status_code == 403
    assert actor_in_body.status_code == 422
    assert approve_by_agent.status_code == 403
    assert client.get(f"/sessions/{sid}", headers=AGENT).status_code == 200


def test_malformed_and_failing_calls_are_json_and_traced(tmp_path: Path) -> None:
    client = TestClient(create_app(harness(tmp_path)), raise_server_exceptions=False)
    sid = client.post(
        "/sessions", json={"request": GOLDEN["request"]}, headers=REQUESTER
    ).json()["session_id"]

    missing = client.get("/sessions/nosuch", headers=AGENT)
    bad_type = client.get(f"/sessions/{sid}/specs/banner", headers=AGENT)
    bad_scope = client.post(
        f"/sessions/{sid}/patch", json={"ops": [], "scope": [123]}, headers=AGENT
    )
    no_text = client.post("/sessions", json={}, headers=REQUESTER)
    tools = [r["tool"] for r in client.get(f"/sessions/{sid}/trace").json()]

    assert missing.status_code == 404 and "세션이 없습니다" in missing.json()["error"]
    assert bad_type.status_code == 422
    assert bad_scope.status_code == 422
    assert no_text.status_code == 422
    assert tools == ["start_session", "describe_spec", "apply_patch"]
