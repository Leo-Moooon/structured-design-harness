"""추적 로그 재실행. 기록된 호출을 새 세션에 같은 순서, 같은 시각, 같은 데이터로 다시 부르고 결과를 비교한다.

검증기는 결정론적이므로, 같은 규칙 버전에서는 로그와 데이터 스냅숏만 있으면 판정과 상태 버전이 그대로 다시 나와야 한다.
기록 뒤에 스펙이나 검사 코드가 바뀌었으면 규칙 버전과 상태 버전은 달라진다. 그때는 통과 여부와 위반만 따로 비교한다.
"""

import datetime as dt
import json
from collections.abc import Callable
from typing import Any

from msgspec import Struct

from src.application.ports import BookCatalog
from src.application.usecases.harness import Caller, Harness
from src.domain.model.book import BookItem
from src.domain.model.brief import BookQuery

_IGNORED_KEYS = {"path", "at"}
# 규칙 자체를 돌려주는 도구. 규칙이 바뀌면 출력이 바뀌는 것이 맞다.
_RULE_TOOLS = {"describe_spec", "describe_design_system"}


class ReplayStep(Struct, frozen=True, kw_only=True):
    index: int
    tool: str
    same_output: bool
    same_state: bool | None
    same_rules: bool | None = None
    recorded_rules: str | None = None
    current_rules: str | None = None


class ReplayReport(Struct, frozen=True, kw_only=True):
    steps: list[ReplayStep]

    @property
    def identical(self) -> bool:
        return all(s.same_output and s.same_state is not False for s in self.steps)

    @property
    def rules_changed(self) -> bool:
        """기록할 때와 지금의 규칙 버전이 다른가."""
        return any(s.same_rules is False for s in self.steps)

    @property
    def reproduced(self) -> bool:
        """재현됐는가. 규칙 버전이 같으면 출력과 상태 버전이 모두 같아야 하고, 다르면 판정만 같으면 된다."""
        return self.identical or (self.rules_changed and self.same_verdicts)

    @property
    def same_verdicts(self) -> bool:
        """규칙 버전과 상태 버전을 빼고 통과 여부와 위반이 모두 같은가. 규칙 조회 결과는 규칙 변경으로 설명된다."""
        return all(
            s.same_output or (self.rules_changed and s.tool in _RULE_TOOLS)
            for s in self.steps
        )


class Clock:
    """재실행 중인 호출의 기록 시각을 돌려준다."""

    def __init__(self) -> None:
        self.now = dt.datetime(2000, 1, 1)

    def __call__(self) -> dt.datetime:
        return self.now


class SnapshotCatalog:
    """기록된 데이터 스냅숏을 돌려준다. 스냅숏이 없으면 대신 쓸 카탈로그로 조회한다."""

    def __init__(self, fallback: BookCatalog) -> None:
        self.next: list[BookItem] | None = None
        self._fallback = fallback

    def query(self, query: BookQuery) -> list[BookItem]:
        if self.next is not None:
            return self.next
        return self._fallback.query(query)


HarnessFactory = Callable[[Clock, SnapshotCatalog], Harness]


def replay(
    records: list[dict[str, Any]],
    build: HarnessFactory,
    fallback: BookCatalog,
    snapshot_of: Callable[[str], list[BookItem] | None] = lambda _: None,
) -> ReplayReport:
    """records는 한 세션의 추적 로그다. snapshot_of(state_version)는 그 상태의 데이터 스냅숏을 준다."""
    clock = Clock()
    catalog = SnapshotCatalog(fallback)
    harness = build(clock, catalog)
    old_sid = records[0]["session_id"] if records else ""
    new_sid = ""
    for record in records:
        clock.now = dt.datetime.fromisoformat(record["at"])
        version = record.get("state_version")
        catalog.next = snapshot_of(version) if version else None
        new_sid = _call(harness, new_sid, record) or new_sid
    replayed = harness.trace(new_sid) if new_sid else []
    steps = [
        ReplayStep(
            index=idx,
            tool=old["tool"],
            same_output=_same(old["output"], old_sid, new["output"], new_sid),
            same_state=(
                None
                if "state_version" not in old
                else old["state_version"] == new["state_version"]
            ),
            same_rules=(
                None
                if old.get("rules_version") is None
                else old["rules_version"] == new.get("rules_version")
            ),
            recorded_rules=old.get("rules_version"),
            current_rules=new.get("rules_version"),
        )
        for idx, (old, new) in enumerate(zip(records, replayed, strict=False))
    ]
    if len(replayed) != len(records):
        steps.append(
            ReplayStep(
                index=len(steps), tool="(줄 수)", same_output=False, same_state=False
            )
        )
    return ReplayReport(steps=steps)


def _call(harness: Harness, sid: str, record: dict[str, Any]) -> str | None:
    """기록 한 줄을 다시 부른다. 세션을 새로 열었으면 새 세션 ID를 돌려준다."""
    tool, data = record["tool"], record["input"]
    caller = Caller(actor=record["actor"], guidance=record.get("guidance_version"))
    output = record["output"]
    if isinstance(output, dict) and isinstance(output.get("error"), list):
        harness.record_rejected(sid, tool, caller, data, output["error"])
        return None
    calls: dict[str, Callable[[], Any]] = {
        "add_message": lambda: harness.add_message(sid, data["text"], caller),
        "describe_design_system": lambda: harness.describe_design_system(sid, caller),
        "describe_spec": lambda: harness.describe_spec(sid, data["event_type"], caller),
        "validate_brief": lambda: harness.validate_brief(sid, data["brief"], caller),
        "validate_page": lambda: harness.validate_page(
            sid, data["page"], caller, dry_run=bool(data.get("dry_run"))
        ),
        "apply_patch": lambda: harness.apply_patch(
            sid, data["ops"], data["scope"], caller
        ),
        "resolve_data": lambda: harness.resolve_data(sid, caller),
        "render_preview": lambda: harness.render_preview(sid, caller),
        "approve_page": lambda: harness.approve_page(sid, caller),
        "get_session": lambda: harness.session(sid, caller),
    }
    if tool == "start_session":
        return harness.start_session(data["request"], caller).session_id
    try:
        calls[tool]()
    except Exception:  # pylint: disable=broad-exception-caught  # noqa: BLE001
        pass  # 오류도 추적 로그에 남았으므로 비교는 로그로 한다
    return None


def _same(old: Any, old_sid: str, new: Any, new_sid: str) -> bool:
    recorded = _norm(old, old_sid)
    return bool(recorded == _project(_norm(new, new_sid), recorded))


def _project(new: Any, old: Any) -> Any:
    """기록에 없던 칸은 비교에서 뺀다. 출력에 칸이 늘어난 것은 판정이 바뀐 것이 아니다."""
    if isinstance(new, dict) and isinstance(old, dict):
        return {k: _project(v, old[k]) for k, v in new.items() if k in old}
    if isinstance(new, list) and isinstance(old, list) and len(new) == len(old):
        return [_project(n, o) for n, o in zip(new, old, strict=True)]
    return new


def _norm(value: Any, sid: str) -> Any:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True).replace(sid, "<sid>")
    return _drop(json.loads(text))


def _drop(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _drop(v) for k, v in value.items() if k not in _IGNORED_KEYS}
    if isinstance(value, list):
        return [_drop(v) for v in value]
    return value
