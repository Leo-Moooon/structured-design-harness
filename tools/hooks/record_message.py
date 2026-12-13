"""메시지 기록 훅 샘플. Claude Code의 UserPromptSubmit 훅으로 건다.

요청자가 메시지를 보내면 에이전트가 받기 전에 이 스크립트가 먼저 돈다.
- 시작: 요청자가 슬래시 명령(기본 /event-page)으로 요청하면, 명령 뒤의 요청을 원문 0번 턴으로 세션을 연다.
  세션 열기도 훅이 맡는 이유다. 명령 없이 시작한 대화는 기록하지 않는다.
- 이후 메시지: 그 대화의 턴으로 기록한다. 메시지가 승인 문구 하나뿐이면 승인까지 부른다.
- 세션 ID와 턴 번호는 에이전트 컨텍스트로 넘긴다. 에이전트는 턴을 쓸 수 없다.

훅은 슬래시 명령을 펼치기 전의 원문을 받는다(Claude Code에서 명령 파일과 스킬 모두 확인).
클라이언트 대화 ID와 하네스 세션 ID의 짝은 SDH_HOOK_STATE 파일에 둔다.
기록에 실패하면 메시지를 막는다. 근거가 될 원문 없이 에이전트가 일하지 않게 하려는 것이다.
표준 라이브러리만 쓰므로 하네스 가상환경 밖의 python3로도 돈다.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

API = os.environ.get("SDH_API_URL", "http://127.0.0.1:8765")
STATE = Path(
    os.environ.get("SDH_HOOK_STATE", str(Path.home() / ".sdh" / "hook_sessions.json"))
)
APPROVE_WORDS = {"승인", "승인합니다"}
COMMAND = os.environ.get("SDH_HOOK_COMMAND", "/event-page")

Post = Callable[[str, dict[str, Any] | None], dict[str, Any]]


def post(path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """요청자 창구로 HTTP API를 부른다. 행위자는 이 입구가 정한다."""
    request = urllib.request.Request(  # noqa: S310
        API + path,
        data=json.dumps(body or {}).encode(),
        headers={"Content-Type": "application/json", "X-SDH-Actor": "requester"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
            return dict(json.loads(response.read()))
    except urllib.error.HTTPError as exc:
        detail = json.loads(exc.read() or b"{}").get("error", exc.reason)
        raise RuntimeError(str(detail)) from exc


def handle(event: dict[str, Any], call: Post = post, state: Path = STATE) -> str | None:
    """훅 입력 하나를 처리하고 에이전트에 넘길 문맥을 돌려준다. 기록 대상이 아니면 None."""
    prompt = str(event.get("prompt", "")).strip()
    client_session = str(event["session_id"])
    sessions: dict[str, str] = (
        json.loads(state.read_text(encoding="utf-8")) if state.exists() else {}
    )
    sid = sessions.get(client_session)
    note = ""
    if sid is None:
        if prompt != COMMAND and not prompt.startswith(COMMAND + " "):
            return None
        request = prompt[len(COMMAND) :].strip()
        if not request:
            raise ValueError(f"{COMMAND} 뒤에 요청 내용을 적어 주세요.")
        started = call("/sessions", {"request": request})
        sid, turn = str(started["session_id"]), int(started["turn"])
        sessions[client_session] = sid
        state.parent.mkdir(parents=True, exist_ok=True)
        state.write_text(json.dumps(sessions, ensure_ascii=False), encoding="utf-8")
    else:
        turn = int(call(f"/sessions/{sid}/messages", {"text": prompt})["turn"])
        if prompt in APPROVE_WORDS:
            try:
                call(f"/sessions/{sid}/approve", None)
                note = " 요청자가 승인해 세션이 닫혔습니다. 디자인 파일은 더 바꿀 수 없습니다."
            except RuntimeError as exc:
                note = f" 승인하지 못했습니다: {exc}"
    return (
        f"[세션 {sid}, 턴 {turn}] 메시지 기록 훅이 이 메시지를 먼저 기록했습니다.{note}"
    )


def main() -> None:
    event = json.load(sys.stdin)
    try:
        context = handle(event)
        if context is None:
            return
    except (OSError, RuntimeError, KeyError, ValueError) as exc:
        print(f"메시지를 기록하지 못해 보내지 않았습니다: {exc}", file=sys.stderr)
        sys.exit(2)  # 2로 끝나면 Claude Code가 메시지를 에이전트에 넘기지 않는다
    output = {
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": context,
        }
    }
    print(json.dumps(output, ensure_ascii=False))


if __name__ == "__main__":
    main()
