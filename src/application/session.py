"""세션 상태. 한 페이지를 두고 이어지는 대화와 그 안의 브리프, 디자인 파일 버전을 담는다."""

import hashlib
import json
from typing import Any

import msgspec
from msgspec import Struct

from src.domain.model.book import BookItem


class Turn(Struct, kw_only=True):
    index: int
    actor: str
    text: str
    at: str


class Review(Struct, kw_only=True):
    decision: str
    reason: str | None
    page_version: str
    actor: str
    at: str
    rules_version: str | None = None


class SessionState(Struct, kw_only=True):
    id: str
    created_at: str
    turns: list[Turn] = []
    blobs: dict[str, str] = {}
    brief_versions: list[str] = []
    page_versions: list[str] = []
    open_paths: list[str] = []
    data_snapshot: list[BookItem] | None = None
    reviews: list[Review] = []
    page_rules: dict[str, str | None] = {}

    @property
    def brief_version(self) -> str | None:
        return self.brief_versions[-1] if self.brief_versions else None

    def add_page_version(self, version: str, rules_version: str | None) -> bool:
        """새 디자인 파일 버전이면 쌓고, 그때의 규칙 버전을 함께 기록한다. 본문에는 두지 않는다."""
        if self.page_versions and self.page_versions[-1] == version:
            return False
        self.page_versions.append(version)
        self.page_rules.setdefault(version, rules_version)
        return True

    @property
    def page_version(self) -> str | None:
        return self.page_versions[-1] if self.page_versions else None

    def doc(self, version: str | None) -> Any:
        return None if version is None else json.loads(self.blobs[version])

    def store(self, doc: Any) -> str:
        text = json.dumps(doc, ensure_ascii=False, sort_keys=True)
        version = hashlib.sha256(text.encode()).hexdigest()[:12]
        self.blobs[version] = text
        return version

    def turn_texts(self) -> list[str]:
        return [turn.text for turn in self.turns]

    def checkpoint(self) -> dict[str, Any]:
        """세션 상태의 스냅숏. 문서 본문(blobs)은 내용 주소로 따로 쌓이므로 버전 목록만 담는다."""
        doc: dict[str, Any] = msgspec.to_builtins(self)
        doc.pop("blobs")
        return doc

    def fingerprint(self) -> str:
        """상태 버전. 세션 ID와 시각은 빼서, 같은 호출을 다시 돌리면 같은 값이 나온다."""
        doc = self.checkpoint()
        for key in ("id", "created_at"):
            doc.pop(key)
        for item in (*doc["turns"], *doc["reviews"]):
            item.pop("at")
        text = json.dumps(doc, ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(text.encode()).hexdigest()[:12]
