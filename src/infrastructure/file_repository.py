"""세션을 디렉터리 하나에 담는 저장소. 상태는 state.json, 추적 로그는 trace.jsonl, 상태 버전별 스냅숏은 checkpoints/다.

한 세션을 고치는 호출의 순서는 usecase가 세션별 잠금으로 맞춘다. 쓰는 프로세스는 HTTP API 하나다.
"""

import json
import os
import tempfile
from pathlib import Path
from typing import Any

import msgspec

from src.application.session import SessionState


class SessionNotFound(KeyError):
    pass


class FileSessionRepository:
    def __init__(self, root: Path) -> None:
        self._root = root
        self._root.mkdir(parents=True, exist_ok=True)

    def _dir(self, session_id: str) -> Path:
        if not session_id.isalnum():
            raise SessionNotFound(session_id)
        return self._root / session_id

    def create(self, state: SessionState) -> None:
        self._dir(state.id).mkdir(parents=True, exist_ok=False)
        self.save(state)

    def load(self, session_id: str) -> SessionState:
        path = self._dir(session_id) / "state.json"
        if not path.exists():
            raise SessionNotFound(session_id)
        return msgspec.json.decode(path.read_bytes(), type=SessionState)

    def save(self, state: SessionState) -> None:
        """임시 파일에 쓰고 바꿔 끼운다. 읽는 쪽은 언제나 완전한 파일을 본다."""
        path = self._dir(state.id) / "state.json"
        data = msgspec.json.format(msgspec.json.encode(state), indent=2)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".state-", suffix=".json")
        with os.fdopen(fd, "wb") as fp:
            fp.write(data)
        os.replace(tmp, path)

    def append_trace(self, session_id: str, record: dict[str, Any]) -> None:
        with (self._dir(session_id) / "trace.jsonl").open("a", encoding="utf-8") as fp:
            fp.write(json.dumps(record, ensure_ascii=False) + "\n")

    def read_trace(self, session_id: str) -> list[dict[str, Any]]:
        path = self._dir(session_id) / "trace.jsonl"
        if not path.exists():
            return []
        return [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line
        ]

    def save_checkpoint(
        self, session_id: str, version: str, checkpoint: dict[str, Any]
    ) -> None:
        """상태 버전마다 한 파일. 같은 버전은 내용도 같으므로 다시 쓰지 않는다."""
        folder = self._dir(session_id) / "checkpoints"
        folder.mkdir(exist_ok=True)
        path = folder / f"{version}.json"
        if not path.exists():
            path.write_text(
                json.dumps(checkpoint, ensure_ascii=False, sort_keys=True),
                encoding="utf-8",
            )

    def load_checkpoint(self, session_id: str, version: str) -> dict[str, Any] | None:
        path = self._dir(session_id) / "checkpoints" / f"{version}.json"
        if not version.isalnum() or not path.exists():
            return None
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        return data

    def write_artifact(self, session_id: str, name: str, content: str) -> str:
        path = self._dir(session_id) / name
        path.write_text(content, encoding="utf-8")
        return str(path.resolve())
