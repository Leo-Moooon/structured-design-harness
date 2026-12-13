"""하네스 usecase. MCP, HTTP, CLI가 모두 이 서비스를 부르고, 호출마다 추적 로그를 남긴다."""

import datetime as dt
import hashlib
import json
import re
import threading
import time
import uuid
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, TypeVar

import msgspec
from msgspec import Struct

from src.application.ports import (
    BookCatalog,
    PageRenderer,
    SessionRepository,
    SpecRepository,
)
from src.application.session import Review, SessionState, Turn
from src.domain.model.brief import Brief
from src.domain.model.catalog import SOURCE_RULES, Action, EventType
from src.domain.model.page import EventPage
from src.domain.model.token import ColorToken, GradientToken
from src.domain.model.violation import Layer, Question, RuleId, Violation
from src.domain.service.catalog_check import check_snapshot
from src.domain.service.normalize import mask_pii
from src.domain.service.patch import (
    PatchError,
    PatchOp,
    PatchTarget,
    ScopeTracker,
    apply_op,
    from_violation_path,
    jsonpath_tokens,
    out_of_scope,
    parse_scope,
    parse_scopes,
)
from src.domain.service.spec_check import block_tag
from src.domain.service.validator import (
    Context,
    sort_violations,
    validate_brief,
    validate_page,
)

_PATH_PATTERN = re.compile(r" - at `(?P<path>[^`]+)`$")
_RULE_CODE = Path(__file__).resolve().parents[2] / "domain"


def _code_version() -> str:
    """불변식과 검사 코드의 버전. 도메인 코드 내용의 해시라 커밋 없이도 정해진다."""
    digest = hashlib.sha256()
    for path in sorted(_RULE_CODE.rglob("*.py")):
        digest.update(path.relative_to(_RULE_CODE).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


RULES_CODE_VERSION = _code_version()
T = TypeVar("T")


class HarnessError(Exception):
    """요청 자체를 처리할 수 없을 때. 위반이 아니라 호출 오류다."""


class Forbidden(HarnessError):
    """이 행위자가 부를 수 없는 도구다."""


class Caller(Struct, frozen=True, kw_only=True):
    """호출한 쪽. 행위자는 입구(HTTP 헤더, MCP 대리자, CLI)가 정하고, 안내 버전은 MCP 대리자가 붙인다."""

    actor: str
    guidance: str | None = None


REQUESTER = Caller(actor="requester")
AGENT = Caller(actor="agent")
DESIGNER = Caller(actor="designer")


class StartResult(Struct, kw_only=True):
    session_id: str
    turn: int


class MessageResult(Struct, kw_only=True):
    turn: int


class BriefResult(Struct, kw_only=True):
    saved: bool
    version: str | None
    ready: bool
    violations: list[Violation]
    questions: list[Question]


class PageResult(Struct, kw_only=True):
    saved: bool
    version: str | None
    ok: bool
    violations: list[Violation]


class PatchResult(Struct, kw_only=True):
    committed: bool
    brief_version: str | None
    page_version: str | None
    changed_paths: list[str]
    new_violations: list[Violation]
    violations: list[Violation]


class DataResult(Struct, kw_only=True):
    count: int
    top: list[dict[str, Any]]
    violations: list[Violation]


class PreviewResult(Struct, kw_only=True):
    path: str
    page_version: str
    ok: bool
    outline: list[str]
    violations: list[Violation]


class ApprovalResult(Struct, kw_only=True):
    page_version: str
    decision: str


class Harness:
    def __init__(
        self,
        repo: SessionRepository,
        specs: SpecRepository,
        books: BookCatalog,
        renderer: PageRenderer,
        now: Callable[[], dt.datetime],
    ) -> None:
        self._repo = repo
        self._specs = specs
        self._books = books
        self._renderer = renderer
        self._now = now
        self._guard = threading.Lock()
        self._locks: dict[str, threading.Lock] = {}

    # --- 세션과 메시지: 요청자 창구만 쓴다 ---

    def start_session(self, request: str, caller: Caller = REQUESTER) -> StartResult:
        _require_actor(caller, "start_session", "requester")
        text = mask_pii(request)
        session_id = uuid.uuid4().hex[:12]
        state = SessionState(id=session_id, created_at=self._stamp())
        state.turns.append(
            Turn(index=0, actor=caller.actor, text=text, at=self._stamp())
        )
        self._repo.create(state)
        self._checkpoint(state)
        result = StartResult(session_id=session_id, turn=0)
        self._trace(state, "start_session", caller, {"request": text}, result, 0.0)
        return result

    def add_message(
        self, session_id: str, text: str, caller: Caller = REQUESTER
    ) -> MessageResult:
        masked = mask_pii(text)
        return self._run(
            session_id,
            "add_message",
            caller,
            {"text": masked},
            lambda s: self._add(s, masked, caller),
            actors=("requester",),
        )

    def _add(self, state: SessionState, text: str, caller: Caller) -> MessageResult:
        turn = Turn(
            index=len(state.turns), actor=caller.actor, text=text, at=self._stamp()
        )
        state.turns.append(turn)
        return MessageResult(turn=turn.index)

    # --- 조회 ---

    def describe_design_system(
        self, session_id: str, caller: Caller = AGENT
    ) -> dict[str, Any]:
        return self._run(
            session_id,
            "describe_design_system",
            caller,
            {},
            lambda _: self._design_system(),
        )

    def _design_system(self) -> dict[str, Any]:
        return {
            "page_schema": msgspec.json.schema(EventPage),
            "brief_schema": msgspec.json.schema(Brief),
            "patch_op_schema": msgspec.json.schema(PatchOp),
            "tokens": {
                "color": [str(c) for c in ColorToken],
                "dark_backgrounds": [str(c) for c in ColorToken if c.tone == "dark"],
                "gradient": [str(g) for g in GradientToken],
            },
            "actions": [str(a) for a in Action],
            "data_sources": {
                str(src): {
                    "metrics": sorted(rule.metrics),
                    "genres": sorted(rule.genres),
                    "max_limit": rule.max_limit,
                }
                for src, rule in SOURCE_RULES.items()
            },
            "text_template": "자유 문구 안에서 {{announce_date}}, {{prizes[0].name}}처럼 브리프의 사실 칸을 참조합니다.",
        }

    def describe_spec(
        self, session_id: str, event_type: str, caller: Caller = AGENT
    ) -> dict[str, Any]:
        return self._run(
            session_id,
            "describe_spec",
            caller,
            {"event_type": event_type},
            lambda _: self._spec(event_type),
        )

    def _spec(self, event_type: str) -> dict[str, Any]:
        kind = self._event_type(event_type)
        spec = self._specs.get(kind)
        return {
            "spec": msgspec.to_builtins(spec),
            "golden_example": self._specs.golden(kind),
        }

    # --- 브리프와 디자인 파일 ---

    def validate_brief(
        self, session_id: str, brief: Any, caller: Caller = AGENT
    ) -> BriefResult:
        return self._run(
            session_id,
            "validate_brief",
            caller,
            {"brief": brief},
            lambda s: self._brief(s, brief),
        )

    def _brief(self, state: SessionState, raw: Any) -> BriefResult:
        _ensure_open(state)
        if state.page_version is not None:
            locked = _violation(
                RuleId.BRIEF_LOCKED,
                "$brief",
                "디자인 파일이 만들어진 뒤에는 브리프를 통째로 바꿀 수 없습니다.",
                "apply_patch로 바꿀 칸만 고치세요.",
            )
            return BriefResult(
                saved=False,
                version=state.brief_version,
                ready=False,
                violations=[locked],
                questions=[],
            )
        brief, errors = _decode(raw, Brief, "$brief")
        if brief is None:
            return BriefResult(
                saved=False,
                version=state.brief_version,
                ready=False,
                violations=errors,
                questions=[],
            )
        report = validate_brief(brief, self._context(state, brief.event_type))
        version = state.store(msgspec.to_builtins(brief))
        if version != state.brief_version:
            state.brief_versions.append(version)
            state.data_snapshot = None
        return BriefResult(
            saved=True,
            version=version,
            ready=report.ready,
            violations=report.violations,
            questions=report.questions,
        )

    def validate_page(
        self,
        session_id: str,
        page: Any,
        caller: Caller = AGENT,
        dry_run: bool = False,
    ) -> PageResult:
        payload: dict[str, Any] = {"page": page}
        if dry_run:
            payload["dry_run"] = True
        return self._run(
            session_id,
            "validate_page",
            caller,
            payload,
            lambda s: self._page(s, page, dry_run),
        )

    def _page(self, state: SessionState, raw: Any, dry_run: bool = False) -> PageResult:
        brief = self._current_brief(state)
        if brief is None:
            missing = _violation(
                RuleId.BRIEF_NOT_READY,
                "$brief",
                "브리프가 아직 없습니다.",
                "validate_brief로 브리프를 먼저 저장하세요.",
            )
            return PageResult(saved=False, version=None, ok=False, violations=[missing])
        if dry_run:
            return self._dry_page(state, raw, brief)
        _ensure_open(state)
        if state.page_version is not None:
            locked = _violation(
                RuleId.PAGE_LOCKED,
                "$",
                "디자인 파일이 이미 있어 통째로 바꿀 수 없습니다.",
                "apply_patch로 바꿀 경로만 고치세요. 위반이 남아 있으면 위반 경로를 범위로 잡으면 됩니다.",
            )
            return PageResult(
                saved=False, version=state.page_version, ok=False, violations=[locked]
            )
        page, errors = _decode(raw, EventPage, "$")
        if page is None:
            return PageResult(
                saved=False, version=state.page_version, ok=False, violations=errors
            )
        violations = validate_page(page, brief, self._context(state, brief.event_type))
        version = state.store(msgspec.to_builtins(page))
        state.add_page_version(version, self._rules_version(state))
        state.open_paths = []
        return PageResult(
            saved=True, version=version, ok=not violations, violations=violations
        )

    def _dry_page(self, state: SessionState, raw: Any, brief: Brief) -> PageResult:
        """저장하지 않고 검사만 한다. 저장된 디자인 파일이 있어도 통째로 다시 검사해 볼 수 있다."""
        page, errors = _decode(raw, EventPage, "$")
        if page is None:
            return PageResult(
                saved=False, version=state.page_version, ok=False, violations=errors
            )
        violations = validate_page(page, brief, self._context(state, brief.event_type))
        return PageResult(
            saved=False,
            version=state.page_version,
            ok=not violations,
            violations=violations,
        )

    def apply_patch(
        self,
        session_id: str,
        ops: Any,
        scope: list[str],
        caller: Caller = AGENT,
    ) -> PatchResult:
        payload = {"ops": ops, "scope": scope}
        return self._run(
            session_id,
            "apply_patch",
            caller,
            payload,
            lambda s: self._patch(s, ops, scope),
        )

    def _patch(
        self, state: SessionState, raw_ops: Any, scope: list[str]
    ) -> PatchResult:
        _ensure_open(state)
        ops, errors = _decode(raw_ops, list[PatchOp], "$ops")
        if ops is None:
            return self._rejected(state, errors, [])
        pointers, scope_errors = parse_scopes(scope)
        if scope_errors:
            return self._rejected(state, scope_errors, [])

        docs = {
            PatchTarget.BRIEF: state.doc(state.brief_version),
            PatchTarget.PAGE: state.doc(state.page_version),
        }
        open_paths = [parse_scope(p) for p in state.open_paths]
        tracker = ScopeTracker(docs, pointers + open_paths)
        before = Counter(
            _key(v, _canonical(v.path)) for v in self._state_violations(state, docs)
        )
        op_errors, changed = _apply_ops(docs, ops, tracker)
        after = self._state_violations(state, docs)
        new = _new_violations(after, before, tracker)
        if op_errors or new:
            return self._rejected(state, sort_violations(op_errors + new), after)

        if docs[PatchTarget.BRIEF] is not None:
            version = state.store(docs[PatchTarget.BRIEF])
            if state.brief_version != version:
                state.brief_versions.append(version)
                state.data_snapshot = None
        if docs[PatchTarget.PAGE] is not None:
            version = state.store(docs[PatchTarget.PAGE])
            state.add_page_version(version, self._rules_version(state))
        state.open_paths = []
        return PatchResult(
            committed=True,
            brief_version=state.brief_version,
            page_version=state.page_version,
            changed_paths=changed,
            new_violations=[],
            violations=after,
        )

    def _rejected(
        self, state: SessionState, new: list[Violation], after: list[Violation]
    ) -> PatchResult:
        state.open_paths = sorted(
            {str(p) for v in new for p in from_violation_path(v.path)}
        )
        return PatchResult(
            committed=False,
            brief_version=state.brief_version,
            page_version=state.page_version,
            changed_paths=[],
            new_violations=new,
            violations=after,
        )

    def _state_violations(
        self, state: SessionState, docs: dict[PatchTarget, Any]
    ) -> list[Violation]:
        brief, _ = _decode(docs[PatchTarget.BRIEF], Brief, "$brief")
        if brief is None:
            return []
        ctx = self._context(state, brief.event_type)
        report = validate_brief(brief, ctx)
        page, _ = _decode(docs[PatchTarget.PAGE], EventPage, "$")
        page_violations = validate_page(page, brief, ctx) if page is not None else []
        return sort_violations(report.violations + page_violations)

    # --- 데이터, 미리보기, 검토 ---

    def resolve_data(self, session_id: str, caller: Caller = AGENT) -> DataResult:
        return self._run(session_id, "resolve_data", caller, {}, self._resolve)

    def _resolve(self, state: SessionState) -> DataResult:
        brief = self._current_brief(state)
        if brief is None or brief.book_query is None:
            raise HarnessError("브리프에 도서 데이터 조건(book_query)이 없습니다.")
        items = self._books.query(brief.book_query)
        state.data_snapshot = items
        return DataResult(
            count=len(items),
            top=[msgspec.to_builtins(i) for i in items[:3]],
            violations=check_snapshot(items, brief.book_query),
        )

    def render_preview(self, session_id: str, caller: Caller = AGENT) -> PreviewResult:
        return self._run(session_id, "render_preview", caller, {}, self._render)

    def _render(self, state: SessionState) -> PreviewResult:
        brief = self._current_brief(state)
        page, _ = _decode(state.doc(state.page_version), EventPage, "$")
        if brief is None or page is None:
            raise HarnessError("브리프와 디자인 파일을 먼저 저장하세요.")
        if state.data_snapshot is None and brief.book_query is not None:
            self._resolve(state)
        books = state.data_snapshot or []
        html = self._renderer.render(page, brief, books)
        path = self._repo.write_artifact(state.id, "preview.html", html)
        violations = validate_page(page, brief, self._context(state, brief.event_type))
        if brief.book_query is not None:
            violations += check_snapshot(books, brief.book_query)
        outline = [
            f"{section.role}: " + ", ".join(block_tag(b) for b in section.blocks)
            for section in page.sections
        ]
        assert state.page_version is not None
        return PreviewResult(
            path=path,
            page_version=state.page_version,
            ok=not violations,
            outline=outline,
            violations=sort_violations(violations),
        )

    def approve_page(
        self, session_id: str, caller: Caller = REQUESTER
    ) -> ApprovalResult:
        """요청자의 승인을 남기고 세션을 닫는다. 디자이너 검토는 세션 밖 절차라 여기서 받지 않는다."""
        return self._run(
            session_id,
            "approve_page",
            caller,
            {},
            lambda s: self._approve(s, caller.actor),
            actors=("requester",),
        )

    def _approve(self, state: SessionState, actor: str) -> ApprovalResult:
        _ensure_open(state)
        if state.page_version is None:
            raise HarnessError("승인할 디자인 파일이 없습니다.")
        failing = self._state_violations(
            state,
            {
                PatchTarget.BRIEF: state.doc(state.brief_version),
                PatchTarget.PAGE: state.doc(state.page_version),
            },
        )
        if failing:
            rules = ", ".join(sorted({v.rule for v in failing}))
            raise HarnessError(
                f"검증을 통과하지 못한 디자인 파일은 승인할 수 없습니다: {rules}. "
                "패치로 고친 뒤 다시 승인하세요."
            )
        state.reviews.append(
            Review(
                decision="approve",
                reason=None,
                page_version=state.page_version,
                actor=actor,
                at=self._stamp(),
                rules_version=self._rules_version(state),
            )
        )
        return ApprovalResult(page_version=state.page_version, decision="approve")

    def session(self, session_id: str, caller: Caller = AGENT) -> dict[str, Any]:
        return self._run(
            session_id,
            "get_session",
            caller,
            {},
            self._session_view,
            actors=("agent", "designer", "requester"),
        )

    @staticmethod
    def _session_view(state: SessionState) -> dict[str, Any]:
        return {
            "id": state.id,
            "turns": msgspec.to_builtins(state.turns),
            "brief_version": state.brief_version,
            "page_version": state.page_version,
            "page_rules_version": state.page_rules.get(state.page_version or ""),
            "brief": state.doc(state.brief_version),
            "page": state.doc(state.page_version),
            "reviews": msgspec.to_builtins(state.reviews),
            "open_paths": state.open_paths,
        }

    def trace(self, session_id: str) -> list[dict[str, Any]]:
        return self._repo.read_trace(session_id)

    # --- 공통 ---

    def record_rejected(
        self, session_id: str, tool: str, caller: Caller, payload: Any, error: Any
    ) -> None:
        """입구에서 형식 오류로 막힌 호출도 추적 로그에 남긴다."""
        with self._lock(session_id):
            state = self._repo.load(session_id)
            self._trace(state, tool, caller, payload, {"error": error}, 0.0)

    def _run(
        self,
        session_id: str,
        tool: str,
        caller: Caller,
        payload: dict[str, Any],
        fn: Callable[[SessionState], T],
        actors: tuple[str, ...] = ("agent", "designer"),
    ) -> T:
        with self._lock(session_id):
            state = self._repo.load(session_id)
            started = time.perf_counter()
            try:
                _require_actor(caller, tool, *actors)
                result = fn(state)
            except HarnessError as exc:
                self._trace(
                    state, tool, caller, payload, {"error": str(exc)}, _ms(started)
                )
                raise
            except Exception as exc:
                error = f"내부 오류: {type(exc).__name__}: {exc}"
                self._trace(
                    state, tool, caller, payload, {"error": error}, _ms(started)
                )
                raise
            self._repo.save(state)
            self._checkpoint(state)
            self._trace(state, tool, caller, payload, result, _ms(started))
            return result

    def _checkpoint(self, state: SessionState) -> None:
        self._repo.save_checkpoint(state.id, state.fingerprint(), state.checkpoint())

    @contextmanager
    def _lock(self, session_id: str) -> Iterator[None]:
        with self._guard:
            lock = self._locks.setdefault(session_id, threading.Lock())
        with lock:
            yield

    def _trace(
        self,
        state: SessionState,
        tool: str,
        caller: Caller,
        payload: Any,
        result: Any,
        latency_ms: float,
    ) -> None:
        output = msgspec.to_builtins(result)
        violations = (
            [*output.get("new_violations", []), *output.get("violations", [])]
            if isinstance(output, dict)
            else []
        )
        record = {
            "at": self._stamp(),
            "session_id": state.id,
            "turn": len(state.turns) - 1,
            "call_id": uuid.uuid4().hex[:8],
            "tool": tool,
            "actor": caller.actor,
            "guidance_version": caller.guidance,
            "input": payload,
            "output": output,
            "violation_rules": sorted(
                {v["rule"] for v in violations if isinstance(v, dict)}
            ),
            "brief_version": state.brief_version,
            "page_version": state.page_version,
            "rules_version": self._rules_version(state),
            "state_version": state.fingerprint(),
            "latency_ms": round(latency_ms, 2),
        }
        self._repo.append_trace(state.id, record)

    def _rules_version(self, state: SessionState) -> str | None:
        """스펙에 적힌 버전, 스펙 내용 해시, 검사 코드 해시. 버전을 안 올리고 고쳐도 기록에서 드러난다."""
        brief = self._current_brief(state)
        if brief is None:
            return None
        spec = self._specs.get(brief.event_type)
        content = hashlib.sha256(msgspec.json.encode(spec)).hexdigest()[:12]
        return f"{spec.version}+spec.{content}+code.{RULES_CODE_VERSION}"

    def _current_brief(self, state: SessionState) -> Brief | None:
        brief, _ = _decode(state.doc(state.brief_version), Brief, "$brief")
        return brief

    def _context(self, state: SessionState, event_type: EventType) -> Context:
        """근거로 쓸 수 있는 것은 요청자 창구가 남긴 턴뿐이다. 다른 턴은 빈 문자열로 둔다."""
        return Context(
            spec=self._specs.get(event_type),
            turns=[t.text if t.actor == "requester" else "" for t in state.turns],
            today=self._now().date(),
        )

    def _event_type(self, value: str) -> EventType:
        try:
            return EventType(value)
        except ValueError as exc:
            raise HarnessError(
                f"모르는 이벤트 유형입니다: {value}. 가능한 값: {', '.join(EventType)}"
            ) from exc

    def _stamp(self) -> str:
        return self._now().isoformat(timespec="seconds")


def _decode(raw: Any, model: type[T], prefix: str) -> tuple[T | None, list[Violation]]:
    if raw is None:
        return None, []
    try:
        return msgspec.json.decode(json.dumps(raw, ensure_ascii=False), type=model), []
    except msgspec.ValidationError as exc:
        return None, [_schema_violation(str(exc), prefix)]
    except (msgspec.DecodeError, TypeError) as exc:
        return None, [
            _violation(
                RuleId.SCHEMA,
                prefix,
                f"JSON을 읽을 수 없습니다: {exc}",
                "올바른 JSON을 보내세요.",
            )
        ]


def _schema_violation(error: str, prefix: str) -> Violation:
    match = _PATH_PATTERN.search(error)
    path = match.group("path") if match else "$"
    if prefix != "$":
        path = prefix + path[1:]
    return Violation(
        rule=RuleId.SCHEMA,
        layer=Layer.SCHEMA,
        path=path,
        message=f"스키마에 맞지 않습니다: {_PATH_PATTERN.sub('', error)}",
        hint="describe_design_system으로 허용되는 토큰, 컴포넌트, 칸을 확인하세요.",
    )


def _violation(rule: RuleId, path: str, message: str, hint: str) -> Violation:
    return Violation(
        rule=rule, layer=Layer.SCHEMA, path=path, message=message, hint=hint
    )


def _apply_ops(
    docs: dict[PatchTarget, Any], ops: list[PatchOp], tracker: ScopeTracker
) -> tuple[list[Violation], list[str]]:
    """연산을 차례로 적용한다. 범위 밖이거나 적용할 수 없거나 스키마에 맞지 않는 연산은 건너뛰고 위반으로 모은다."""
    errors: list[Violation] = []
    changed: list[str] = []
    for idx, op in enumerate(ops):
        doc = docs[op.target]
        if doc is None:
            errors.append(
                _violation(
                    RuleId.PATCH_INVALID,
                    f"$ops[{idx}]",
                    f"{op.target}가 아직 없습니다.",
                    "먼저 저장하세요.",
                )
            )
            continue
        try:
            if not tracker.allows(op):
                errors.append(out_of_scope(idx, op))
                continue
            candidate = apply_op(doc, op)
        except PatchError as exc:
            errors.append(
                _violation(
                    RuleId.PATCH_INVALID, f"$ops[{idx}]", str(exc), "경로를 확인하세요."
                )
            )
            continue
        model: type[Brief] | type[EventPage] = (
            Brief if op.target == PatchTarget.BRIEF else EventPage
        )
        prefix = "$brief" if op.target == PatchTarget.BRIEF else "$"
        decoded, schema_errors = _decode(candidate, model, prefix)
        if schema_errors:
            errors.extend(schema_errors)
            continue
        normalized = msgspec.to_builtins(decoded)
        tracker.record(op)
        if normalized != doc:
            changed.append(f"{op.target}:{op.path}")
        docs[op.target] = normalized
    return errors, changed


def _new_violations(
    after: list[Violation],
    before: Counter[tuple[str, str, str]],
    tracker: ScopeTracker,
) -> list[Violation]:
    """패치 전에 없던 위반. 같은 열쇠의 위반이 패치 전보다 많아진 만큼이 새 위반이다."""
    seen: Counter[tuple[str, str, str]] = Counter()
    new: list[Violation] = []
    for violation in after:
        key = _key(violation, tracker.violation_origin(violation.path))
        seen[key] += 1
        if seen[key] > before[key]:
            new.append(violation)
    return new


def _key(violation: Violation, origin: str) -> tuple[str, str, str]:
    """같은 위반인지 가르는 열쇠: 규칙, 패치 전 좌표의 경로, 메시지(경품 이름, 빠진 순위 같은 대상)."""
    return (violation.rule, origin, violation.message)


def _canonical(path: str) -> str:
    if path.startswith("$brief"):
        return f"{PatchTarget.BRIEF}:/" + "/".join(
            jsonpath_tokens(path[len("$brief") :])
        )
    if path.startswith("$"):
        return f"{PatchTarget.PAGE}:/" + "/".join(jsonpath_tokens(path[1:]))
    return path


def _ensure_open(state: SessionState) -> None:
    """승인된 세션은 닫힌 것으로 보고, 요청서와 디자인 파일을 더 바꾸지 않는다."""
    if any(r.decision == "approve" for r in state.reviews):
        raise HarnessError(
            "승인된 세션이라 디자인 파일을 바꿀 수 없습니다. 새 요청이면 새 세션을 여세요."
        )


def _require_actor(caller: Caller, tool: str, *actors: str) -> None:
    if caller.actor not in actors:
        raise Forbidden(
            f"{tool}는 {', '.join(actors)}만 부를 수 있습니다. 지금 행위자: {caller.actor}"
        )


def _ms(started: float) -> float:
    return (time.perf_counter() - started) * 1000
