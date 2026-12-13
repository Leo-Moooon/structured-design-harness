"""MCP 서버. 로직 없이 HTTP API를 부르는 대리자다. 도구 설명이 곧 에이전트 안내다.

에이전트는 턴을 쓰지 못한다. 요청 원문과 이후 메시지는 요청자 창구가 HTTP API에 남기고,
에이전트는 메시지에 붙어 오는 세션 ID와 턴 번호만 받는다. 그래서 세션 열기와 메시지 남기기는 도구로 열지 않는다.
"""

import hashlib
import json
import os
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer

DEFAULT_API_URL = os.environ.get("SDH_API_URL", "http://127.0.0.1:8765")

INSTRUCTIONS = """\
이벤트 페이지 디자인 파일을 만드는 하네스입니다. 규칙은 하네스가 판정하고, 당신은 요청을 해석해 브리프와 디자인 파일을 제안합니다.
1. 요청자의 메시지는 요청자 창구가 세션에 턴으로 남깁니다. 메시지 앞의 [세션 ID, 턴 번호]를 그대로 쓰세요. 턴 내용은 get_session으로 볼 수 있습니다.
2. describe_spec으로 유형별 구성, 필수 칸, 작업 순서(playbook), 정답 예시를 보세요. 그 playbook을 따르세요.
3. 날짜, 인원, 경품, 순위 기준은 요청자 턴의 원문 근거(evidence)와 함께 브리프에 넣고, 원문에 없으면 지어내지 말고 요청자에게 물으세요.
4. 디자인 파일의 사실 값은 브리프 참조로만 쓰세요. 디자인 파일은 validate_page로 한 번 저장한 뒤에는 apply_patch로만 고칩니다. 위반이 오면 위반 경로만 고치세요.
5. 검사는 밀리초 단위라 횟수 제한이 없습니다. 저장 전 초안은 validate_page(dry_run=true)로 자유롭게 여러 번 검사하세요. 같은 위반이 반복되거나 위반 수가 줄지 않으면 멈추고 남은 위반을 요청자에게 알리세요.
6. 요청에 시안 이미지가 붙으면 구성, 배치, 문구 의도만 참고하세요. 이미지 속 날짜, 수량, 경품은 근거가 아닙니다. 요청자 턴에 없으면 물으세요. 토큰 밖 색은 가까운 토큰으로 바꾸고 요청자에게 알리세요.
7. 규칙과 충돌하는 요청은 위반의 hint에 있는 대안을 제안하고 거절하세요.
"""


class HarnessClient:
    """HTTP API 호출을 도구 하나씩으로 감싼다. 행위자는 언제나 agent다."""

    def __init__(self, http: httpx.Client) -> None:
        self._http = http
        self._headers = {
            "X-SDH-Actor": "agent",
            "X-SDH-Guidance": GUIDANCE_VERSION,
        }

    def _call(self, method: str, path: str, body: dict[str, Any] | None = None) -> str:
        response = self._http.request(method, path, json=body, headers=self._headers)
        try:
            data = response.json()
        except ValueError:
            data = {"status": response.status_code, "body": response.text[:2000]}
        if response.status_code >= 400:
            return json.dumps({"error": data}, ensure_ascii=False)
        return json.dumps(data, ensure_ascii=False)

    def describe_design_system(self, session_id: str) -> str:
        return self._call("GET", f"/sessions/{session_id}/design-system")

    def describe_spec(self, session_id: str, event_type: str) -> str:
        return self._call("GET", f"/sessions/{session_id}/specs/{event_type}")

    def validate_brief(self, session_id: str, brief: dict[str, Any]) -> str:
        return self._call("POST", f"/sessions/{session_id}/brief", {"brief": brief})

    def validate_page(
        self, session_id: str, page: dict[str, Any], dry_run: bool = False
    ) -> str:
        return self._call(
            "POST",
            f"/sessions/{session_id}/page",
            {"page": page, "dry_run": dry_run},
        )

    def apply_patch(
        self, session_id: str, ops: list[dict[str, Any]], scope: list[str]
    ) -> str:
        return self._call(
            "POST", f"/sessions/{session_id}/patch", {"ops": ops, "scope": scope}
        )

    def resolve_data(self, session_id: str) -> str:
        return self._call("POST", f"/sessions/{session_id}/data")

    def render_preview(self, session_id: str) -> str:
        return self._call("POST", f"/sessions/{session_id}/preview")

    def get_session(self, session_id: str) -> str:
        return self._call("GET", f"/sessions/{session_id}")


TOOL_DESCRIPTIONS: dict[str, str] = {
    "describe_design_system": "디자인 파일과 브리프의 JSON 스키마, 토큰, 동작 카탈로그, 데이터 소스를 돌려줍니다.",
    "describe_spec": "이벤트 유형의 섹션 구성, 필수 칸, 되물을 질문, 작업 순서(playbook), 정답 예시를 돌려줍니다. 유형: ranking_with_participation",
    "validate_brief": (
        "브리프를 검사하고 저장합니다. 사실 칸마다 evidence {turn, quote}가 요청자 턴의 원문과 맞는지, 값이 그 구절에서 나오는지 봅니다. "
        "questions가 있으면 요청자에게 물으세요. 디자인 파일이 생긴 뒤에는 apply_patch를 쓰세요."
    ),
    "validate_page": (
        "디자인 파일을 검사하고 초안으로 저장합니다. 세션마다 한 번만 저장되고, 그 뒤로는 apply_patch로만 고칩니다. "
        "dry_run=true면 저장하지 않고 검사만 합니다. 저장 전 초안을 자유롭게 여러 번 검사해 보세요. "
        "위반은 schema, spec, invariant, catalog, fact 층 순서로 옵니다. 각 위반의 path와 hint를 보고 그 경로만 고치세요."
    ),
    "apply_patch": (
        "브리프나 디자인 파일을 패치로 고칩니다. ops: [{target: brief|page, op: add|replace|remove, path: JSON Pointer, value}]. "
        "scope: 연산 단위의 좁은 범위 목록(예: page:/sections/1/blocks/-, brief:/prizes/-, brief:/evidence, page:/title). "
        "범위는 패치 전 문서의 위치로 봅니다. 새 위반이 생기면 아무것도 바뀌지 않고 거부됩니다. "
        "그때는 위반이 가리킨 경로의 연산을 더해 전체 연산을 다시 보내세요."
    ),
    "resolve_data": "브리프의 도서 데이터 조건으로 실제 목록을 조회해 스냅숏으로 남기고, 개수, 표지, 판본 중복을 검사합니다. 책 목록은 디자인 파일에 쓰지 않습니다.",
    "render_preview": "현재 디자인 파일을 HTML 미리보기로 그리고 파일 경로, 구성 요약, 남은 위반을 돌려줍니다.",
    "get_session": "세션의 턴(요청자 메시지), 현재 브리프와 디자인 파일, 검토 기록을 돌려줍니다.",
}

GUIDANCE_VERSION = hashlib.sha256(
    (
        INSTRUCTIONS + json.dumps(TOOL_DESCRIPTIONS, ensure_ascii=False, sort_keys=True)
    ).encode()
).hexdigest()[:12]


def build_server(client: HarnessClient) -> MCPServer:
    server: MCPServer = MCPServer(name="sdh", instructions=INSTRUCTIONS)
    for name, description in TOOL_DESCRIPTIONS.items():
        server.tool(name=name, description=description, structured_output=False)(
            getattr(client, name)
        )
    return server


def main() -> None:
    client = HarnessClient(httpx.Client(base_url=DEFAULT_API_URL, timeout=30))
    build_server(client).run("stdio")
