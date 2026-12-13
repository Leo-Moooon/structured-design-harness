"""sdh 명령. 서버 실행, MCP 대리자 실행, 승인 대행, 추적 로그 조회, 재실행.

승인과 조회는 HTTP API를 거친다. 세션 파일에 쓰는 것은 HTTP API 서버 하나뿐이다.
재실행은 세션 폴더를 읽기만 하고, 다시 돌리는 세션은 임시 폴더에 만든다.
"""

import json
import os
from collections import Counter
from pathlib import Path
from typing import Any

import click
import httpx
import uvicorn

from src.api.http.app import ACTOR_HEADER, create_app
from src.api.mcp.server import main as run_mcp
from src.api.wiring import DEFAULT_DATA_DIR, build_harness, replay_folder
from src.application.usecases.replay import ReplayReport

DEFAULT_API_URL = os.environ.get("SDH_API_URL", "http://127.0.0.1:8765")


def api_client(base_url: str, actor: str = "designer") -> httpx.Client:
    """HTTP API를 부르는 클라이언트. 행위자는 입구가 정하므로 명령마다 고른다. 테스트에서 바꿔 끼운다."""
    return httpx.Client(base_url=base_url, headers={ACTOR_HEADER: actor}, timeout=30)


def _call(client: httpx.Client, method: str, path: str, body: Any = None) -> Any:
    response = client.request(method, path, json=body)
    data = response.json()
    if response.status_code >= 400:
        raise click.ClickException(str(data.get("error", data)))
    return data


@click.group()
@click.option(
    "--data-dir",
    type=click.Path(path_type=Path),
    default=DEFAULT_DATA_DIR,
    show_default=True,
)
@click.pass_context
def cmd(ctx: click.Context, data_dir: Path) -> None:
    ctx.obj = data_dir


@cmd.command()
@click.option("--host", default="127.0.0.1", show_default=True)
@click.option("--port", default=8765, show_default=True)
@click.pass_obj
def serve(data_dir: Path, host: str, port: int) -> None:
    """HTTP API 서버를 띄웁니다."""
    uvicorn.run(
        create_app(build_harness(data_dir)), host=host, port=port, log_level="warning"
    )


@cmd.command()
def mcp() -> None:
    """HTTP API를 부르는 MCP 서버를 stdio로 띄웁니다. 주소는 SDH_API_URL로 정합니다."""
    run_mcp()


@cmd.command()
@click.argument("session_id")
@click.option("--api-url", default=DEFAULT_API_URL, show_default=True)
def approve(session_id: str, api_url: str) -> None:
    """요청자 창구를 대신해 승인을 남깁니다. 평소에는 메시지 기록 훅이 이 호출을 합니다."""
    with api_client(api_url, "requester") as client:
        result = _call(client, "POST", f"/sessions/{session_id}/approve")
    click.echo(
        f"디자인 파일 {result['page_version']}을 승인했습니다. 세션이 닫혔습니다."
    )


@cmd.command()
@click.argument("session_id")
@click.option(
    "--summary", is_flag=True, help="도구별 호출 수와 위반 규칙만 요약합니다."
)
@click.option("--api-url", default=DEFAULT_API_URL, show_default=True)
def trace(session_id: str, summary: bool, api_url: str) -> None:
    """세션의 추적 로그를 HTTP API에서 읽어 보여 줍니다."""
    with api_client(api_url) as client:
        records = _call(client, "GET", f"/sessions/{session_id}/trace")
    if not summary:
        for record in records:
            click.echo(json.dumps(record, ensure_ascii=False))
        return
    tools = Counter(r["tool"] for r in records)
    rules = Counter(rule for r in records for rule in r["violation_rules"])
    patches = [r for r in records if r["tool"] == "apply_patch"]
    committed = sum(1 for r in patches if r["output"].get("committed"))
    click.echo(
        f"호출 {len(records)}회: "
        + ", ".join(f"{k} {v}" for k, v in tools.most_common())
    )
    click.echo(
        f"패치 {len(patches)}회 중 반영 {committed}회, 거부 {len(patches) - committed}회"
    )
    click.echo(
        "위반 규칙: "
        + (", ".join(f"{k} {v}" for k, v in rules.most_common()) or "없음")
    )


@cmd.command()
@click.argument("targets", nargs=-1, required=True)
@click.pass_obj
def replay(data_dir: Path, targets: tuple[str, ...]) -> None:
    """추적 로그를 새 세션에 다시 돌려 판정이 재현되는지 봅니다. 세션 ID나 세션 폴더 경로를 받습니다.

    이의 처리 때 운영자가 씁니다. 하나라도 재현되지 않으면 종료 코드 1로 끝납니다.
    """
    failed = 0
    for target in targets:
        folder = Path(target) if Path(target).is_dir() else data_dir / target
        if not (folder / "trace.jsonl").is_file():
            raise click.ClickException(f"추적 로그가 없습니다: {target}")
        report = replay_folder(folder)
        click.echo(f"{target}: {_describe(report)}")
        failed += not report.reproduced
    if failed:
        raise click.exceptions.Exit(1)


def _describe(report: ReplayReport) -> str:
    calls = len(report.steps)
    if report.identical:
        return f"재현됐습니다. 호출 {calls}개의 판정과 상태 버전이 같습니다."
    if report.rules_changed and report.same_verdicts:
        changed = next(s for s in report.steps if s.same_rules is False)
        return (
            f"재현됐습니다. 기록 뒤 규칙 버전이 바뀌었고, 호출 {calls}개의 통과 여부와 위반은 같습니다."
            f"\n  - 기록: {changed.recorded_rules}"
            f"\n  - 지금: {changed.current_rules}"
            "\n  - 상태 버전은 규칙 버전을 담고 있어 함께 달라집니다."
        )
    diffs = [s for s in report.steps if not s.same_output or s.same_state is False]
    head = (
        "기록 뒤 규칙 버전이 바뀌었고 판정도 다릅니다."
        if report.rules_changed
        else "판정이 다릅니다."
    )
    return f"재현되지 않았습니다. {head}" + "".join(
        f"\n  - {s.index}번 {s.tool}" for s in diffs
    )


if __name__ == "__main__":
    cmd()  # pylint: disable=no-value-for-parameter
