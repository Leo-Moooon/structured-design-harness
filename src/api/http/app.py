"""HTTP API. 세션 저장소와 추적 로그를 가진 중앙 서버다.

행위자는 요청 본문이 아니라 입구가 정한다. 시연에서는 `X-SDH-Actor` 헤더가 인증을 대신한다.
요청자 창구(메신저 봇, 입력 훅)는 requester, MCP 대리자는 agent, 디자이너 CLI는 designer로 부른다.
"""

import json
from typing import Any

import msgspec
from fastapi import FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from src.application.usecases.harness import Caller, Forbidden, Harness, HarnessError
from src.infrastructure.file_repository import SessionNotFound

ACTOR_HEADER = "X-SDH-Actor"
GUIDANCE_HEADER = "X-SDH-Guidance"


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StartBody(_Body):
    request: str


class MessageBody(_Body):
    text: str


class BriefBody(_Body):
    brief: Any


class PageBody(_Body):
    page: Any
    dry_run: bool = False


class PatchBody(_Body):
    ops: Any
    scope: list[str] = []


def create_app(harness: Harness) -> FastAPI:  # noqa: C901
    app = FastAPI(title="structured-design-harness")

    def caller(actor: str | None, guidance: str | None) -> Caller:
        return Caller(actor=actor or "unknown", guidance=guidance)

    @app.exception_handler(Forbidden)
    async def _forbidden(_: Request, exc: Forbidden) -> JSONResponse:
        return JSONResponse(status_code=403, content={"error": str(exc)})

    @app.exception_handler(HarnessError)
    async def _harness_error(_: Request, exc: HarnessError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"error": str(exc)})

    @app.exception_handler(SessionNotFound)
    async def _not_found(_: Request, exc: SessionNotFound) -> JSONResponse:
        return JSONResponse(
            status_code=404, content={"error": f"세션이 없습니다: {exc.args[0]}"}
        )

    @app.exception_handler(RequestValidationError)
    async def _invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {"loc": list(e.get("loc", ())), "msg": e.get("msg", "")}
            for e in exc.errors()
        ]
        session_id = request.path_params.get("session_id")
        route = request.scope.get("route")
        if session_id and route is not None:
            try:
                body = json.loads(await request.body() or b"null")
            except json.JSONDecodeError:
                body = None
            try:
                harness.record_rejected(
                    session_id,
                    route.name,
                    caller(
                        request.headers.get(ACTOR_HEADER),
                        request.headers.get(GUIDANCE_HEADER),
                    ),
                    body,
                    errors,
                )
            except SessionNotFound:
                pass
        return JSONResponse(status_code=422, content={"error": errors})

    @app.exception_handler(Exception)
    async def _internal(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content={"error": f"내부 오류입니다: {type(exc).__name__}"},
        )

    @app.post("/sessions")
    def start_session(
        body: StartBody,
        x_sdh_actor: str | None = Header(default=None),
        x_sdh_guidance: str | None = Header(default=None),
    ) -> Any:
        return _out(
            harness.start_session(body.request, caller(x_sdh_actor, x_sdh_guidance))
        )

    @app.post("/sessions/{session_id}/messages")
    def add_message(
        session_id: str,
        body: MessageBody,
        x_sdh_actor: str | None = Header(default=None),
        x_sdh_guidance: str | None = Header(default=None),
    ) -> Any:
        return _out(
            harness.add_message(
                session_id, body.text, caller(x_sdh_actor, x_sdh_guidance)
            )
        )

    @app.get("/sessions/{session_id}/design-system")
    def describe_design_system(
        session_id: str,
        x_sdh_actor: str | None = Header(default=None),
        x_sdh_guidance: str | None = Header(default=None),
    ) -> Any:
        return harness.describe_design_system(
            session_id, caller(x_sdh_actor, x_sdh_guidance)
        )

    @app.get("/sessions/{session_id}/specs/{event_type}")
    def describe_spec(
        session_id: str,
        event_type: str,
        x_sdh_actor: str | None = Header(default=None),
        x_sdh_guidance: str | None = Header(default=None),
    ) -> Any:
        return harness.describe_spec(
            session_id, event_type, caller(x_sdh_actor, x_sdh_guidance)
        )

    @app.post("/sessions/{session_id}/brief")
    def validate_brief(
        session_id: str,
        body: BriefBody,
        x_sdh_actor: str | None = Header(default=None),
        x_sdh_guidance: str | None = Header(default=None),
    ) -> Any:
        return _out(
            harness.validate_brief(
                session_id, body.brief, caller(x_sdh_actor, x_sdh_guidance)
            )
        )

    @app.post("/sessions/{session_id}/page")
    def validate_page(
        session_id: str,
        body: PageBody,
        x_sdh_actor: str | None = Header(default=None),
        x_sdh_guidance: str | None = Header(default=None),
    ) -> Any:
        return _out(
            harness.validate_page(
                session_id,
                body.page,
                caller(x_sdh_actor, x_sdh_guidance),
                dry_run=body.dry_run,
            )
        )

    @app.post("/sessions/{session_id}/patch")
    def apply_patch(
        session_id: str,
        body: PatchBody,
        x_sdh_actor: str | None = Header(default=None),
        x_sdh_guidance: str | None = Header(default=None),
    ) -> Any:
        return _out(
            harness.apply_patch(
                session_id, body.ops, body.scope, caller(x_sdh_actor, x_sdh_guidance)
            )
        )

    @app.post("/sessions/{session_id}/data")
    def resolve_data(
        session_id: str,
        x_sdh_actor: str | None = Header(default=None),
        x_sdh_guidance: str | None = Header(default=None),
    ) -> Any:
        return _out(
            harness.resolve_data(session_id, caller(x_sdh_actor, x_sdh_guidance))
        )

    @app.post("/sessions/{session_id}/preview")
    def render_preview(
        session_id: str,
        x_sdh_actor: str | None = Header(default=None),
        x_sdh_guidance: str | None = Header(default=None),
    ) -> Any:
        return _out(
            harness.render_preview(session_id, caller(x_sdh_actor, x_sdh_guidance))
        )

    @app.post("/sessions/{session_id}/approve")
    def approve_page(
        session_id: str,
        x_sdh_actor: str | None = Header(default=None),
        x_sdh_guidance: str | None = Header(default=None),
    ) -> Any:
        return _out(
            harness.approve_page(session_id, caller(x_sdh_actor, x_sdh_guidance))
        )

    @app.get("/sessions/{session_id}")
    def get_session(
        session_id: str,
        x_sdh_actor: str | None = Header(default=None),
        x_sdh_guidance: str | None = Header(default=None),
    ) -> Any:
        return harness.session(session_id, caller(x_sdh_actor, x_sdh_guidance))

    @app.get("/sessions/{session_id}/trace")
    def trace(session_id: str) -> Any:
        return harness.trace(session_id)

    return app


def _out(result: object) -> Any:
    return msgspec.to_builtins(result)
