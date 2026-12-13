"""specs/ 디렉터리의 유형별 스펙 파일과 정답 예시를 읽는다."""

import json
from pathlib import Path
from typing import Any

import msgspec

from src.domain.model.catalog import EventType
from src.domain.model.spec import EventSpec

DEFAULT_SPECS_DIR = Path(__file__).resolve().parents[2] / "specs"


class SpecFiles:
    def __init__(self, root: Path = DEFAULT_SPECS_DIR) -> None:
        self._root = root

    def get(self, event_type: EventType) -> EventSpec:
        path = self._root / f"{event_type}.json"
        return msgspec.json.decode(path.read_bytes(), type=EventSpec)

    def golden(self, event_type: EventType) -> dict[str, Any]:
        base = self._root / "golden" / str(event_type)
        return {
            "request": (base / "request.txt").read_text(encoding="utf-8").strip(),
            "brief": json.loads((base / "brief.json").read_text(encoding="utf-8")),
            "page": json.loads((base / "page.json").read_text(encoding="utf-8")),
        }
