import asyncio
import json
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from src.api.http.app import create_app
from src.api.mcp.server import (
    GUIDANCE_VERSION,
    TOOL_DESCRIPTIONS,
    HarnessClient,
    build_server,
)
from tests.builders import GOLDEN, harness


def test_mcp_tools_forward_to_the_http_api_as_the_agent(tmp_path: Path) -> None:
    http = TestClient(create_app(harness(tmp_path)))
    sid = http.post(
        "/sessions",
        json={"request": GOLDEN["request"]},
        headers={"X-SDH-Actor": "requester"},
    ).json()["session_id"]
    client = HarnessClient(http)

    spec = json.loads(client.describe_spec(sid, "ranking_with_participation"))
    design = json.loads(client.describe_design_system(sid))
    brief = json.loads(client.validate_brief(sid, GOLDEN["brief"]))
    page = json.loads(client.validate_page(sid, GOLDEN["page"]))
    patch = json.loads(client.apply_patch(sid, [], ["page:/sections/0/blocks"]))
    data = json.loads(client.resolve_data(sid))
    preview = json.loads(client.render_preview(sid))
    session = json.loads(client.get_session(sid))
    trace = http.get(f"/sessions/{sid}/trace").json()

    assert "playbook" in spec["spec"] and "tokens" in design
    assert brief["ready"] and page["ok"] and patch["committed"]
    assert data["count"] == 20 and preview["ok"]
    assert session["page_version"] == page["version"]
    assert {r["actor"] for r in trace[1:]} == {"agent"}
    assert {r["guidance_version"] for r in trace[1:]} == {GUIDANCE_VERSION}


def test_http_errors_come_back_as_tool_text(tmp_path: Path) -> None:
    client = HarnessClient(TestClient(create_app(harness(tmp_path))))

    assert "error" in json.loads(client.get_session("nosuch"))


def test_non_json_error_body_does_not_break_the_proxy() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(502, text="Bad Gateway")

    client = HarnessClient(
        httpx.Client(transport=httpx.MockTransport(handler), base_url="http://x")
    )

    assert json.loads(client.get_session("abc")) == {
        "error": {"status": 502, "body": "Bad Gateway"}
    }


def test_agent_cannot_open_sessions_or_write_turns(tmp_path: Path) -> None:
    server = build_server(HarnessClient(TestClient(create_app(harness(tmp_path)))))

    tools = sorted(t.name for t in asyncio.run(server.list_tools()))

    assert tools == sorted(TOOL_DESCRIPTIONS)
    assert "start_session" not in tools and "add_message" not in tools
