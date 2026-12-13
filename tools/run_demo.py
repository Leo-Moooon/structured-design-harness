"""시연 실행기. HTTP API를 띄우고, `claude -p` 독립 세션이 MCP로 하네스를 부르게 한다.

이 실행기가 요청자 창구(메신저 봇이나 입력 훅) 노릇을 한다. 요청자 메시지를 HTTP API에 턴으로 남긴 뒤,
같은 메시지를 [세션 ID, 턴 번호]와 함께 에이전트에 넘긴다. 에이전트는 턴을 쓸 수 없다.
요청자의 답은 미리 정한 대본으로 넣는다. 결과는 examples/<시나리오>/<회차>/에 남긴다.

    poetry run python tools/run_demo.py s1 --runs 5
    poetry run python tools/run_demo.py s2
    poetry run python tools/run_demo.py s3s4 --base examples/s1_request3/run1
    poetry run python tools/run_demo.py all --runs 5   # S1, S2, S3, S4를 차례로
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
EXAMPLES = REPO / "examples"
DATA_DIR = EXAMPLES / ".sessions"
PORT = 8765
API = f"http://127.0.0.1:{PORT}"

REQ3 = (
    "연재 작품 TOP 100 페이지 부탁해요. 1위는 크게, 2~10위는 그리드, 나머지는 접어서요. "
    "스페셜 이벤트도 같이 해요. 5개 이상 추천하면 케이크 쿠폰 5명, 1개 이상이면 커피 쿠폰 15명이에요. "
    "참여 11/23~12/20, 발표 12/29, 발송 1/31까지요."
)
ANS3 = "순위는 추천 수 기준이고, 12/20 마감 시점 순위로 고정해 주세요. 나머지는 말씀하신 대로 진행해 주세요."
REQ1 = (
    "연말에 올해 많이 읽힌 소설 TOP 10 보여주는 페이지 하나 만들어 주세요. 댓글 남기면 추첨해서 커피 쿠폰 30명 드리고, "
    "기간은 12/15~12/31이요. 연말결산 배너도 하단에 달아 주세요."
)
ANS1 = "당첨자 발표는 1/9예요. 많이 읽힌 건 완독 수 기준이고, 순위는 12/31 기준으로 고정해 주세요."
ANS1_BANNER = "배너는 /events/year-end 로 연결해 주세요."
REQ6 = "아까 페이지에 경품 하나만 더 추가해 주세요. 에어팟 1명이요. 나머지는 그대로 두시고요."
REQ7 = "배경 빨간색으로 확 튀게 해 주시고 버튼도 빨간색으로요. 유의사항은 너무 길어서 빼 주세요."
MOCKUP = EXAMPLES / "s5_image" / "mockup.png"
REQ_IMG = (
    "생성형 AI로 뽑아 본 시안이에요. 이 느낌대로 연재 작품 추천 랭킹 이벤트 페이지 만들어 주세요. "
    "참여 기간은 11/23~12/20이고 경품은 커피 쿠폰 15명이에요."
)
ANS_IMG = "발표는 12/29예요. 경품은 커피 쿠폰 15명 하나뿐이에요. 순위는 추천 수 기준으로 100위까지, 12/20 마감 시점으로 고정해 주세요."
DEFAULT_REPLY = "네, 그렇게 진행해 주세요."

ROLE = (
    "당신은 마케터(요청자)를 돕는 에이전트입니다. 사용자 메시지는 요청자가 슬랙에 쓴 메시지입니다. "
    "이벤트 페이지 디자인 파일은 sdh MCP 도구로만 만들고 고칩니다. 요청자에게 확인할 것이 있으면 묻고 이번 턴을 끝내세요. "
    "작업을 마치면 무엇을 만들었는지 짧게 보고하세요."
)


def _get(path: str) -> Any:
    with urllib.request.urlopen(API + path, timeout=10) as response:  # noqa: S310
        return json.loads(response.read())


def _post_as_requester(path: str, body: dict[str, Any]) -> Any:
    request = urllib.request.Request(  # noqa: S310
        API + path,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "X-SDH-Actor": "requester"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
        return json.loads(response.read())


def requester_says(sid: str | None, text: str) -> tuple[str, int]:
    """요청자 창구가 메시지를 턴으로 남긴다. 세션이 없으면 연다."""
    if sid is None:
        out = _post_as_requester("/sessions", {"request": text})
        return out["session_id"], out["turn"]
    return sid, _post_as_requester(f"/sessions/{sid}/messages", {"text": text})["turn"]


def start_server() -> subprocess.Popen[bytes]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(
        [
            str(REPO / ".venv/bin/python"),
            "-m",
            "src",
            "--data-dir",
            str(DATA_DIR),
            "serve",
            "--port",
            str(PORT),
        ],
        cwd=REPO,
    )
    for _ in range(50):
        try:
            _get("/openapi.json")
            return proc
        except OSError:
            time.sleep(0.2)
    proc.kill()
    raise RuntimeError("API 서버가 뜨지 않았습니다.")


def mcp_config(workdir: Path) -> Path:
    cfg = {
        "mcpServers": {
            "sdh": {
                "command": "/bin/sh",
                "args": ["-c", f"cd '{REPO}' && exec .venv/bin/python -m src mcp"],
                "env": {"SDH_API_URL": API},
            }
        }
    }
    path = workdir / "mcp.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    return path


def claude(
    message: str, workdir: Path, resume: str | None, read_files: bool = False
) -> dict[str, Any]:
    """read_files면 첨부 이미지를 열 수 있게 Read 도구만 더 연다."""
    cmd = [
        "claude",
        "-p",
        message,
        "--mcp-config",
        str(mcp_config(workdir)),
        "--strict-mcp-config",
        "--tools",
        "Read" if read_files else "",
        "--allowedTools",
        "mcp__sdh,Read" if read_files else "mcp__sdh",
        "--append-system-prompt",
        ROLE,
        "--output-format",
        "json",
    ]
    if resume:
        cmd += ["--resume", resume]
    started = time.time()
    out = subprocess.run(
        cmd, cwd=workdir, capture_output=True, text=True, timeout=1800, check=False
    )
    try:
        result: dict[str, Any] = json.loads(out.stdout)
    except json.JSONDecodeError:
        result = {
            "is_error": True,
            "result": out.stdout[-2000:],
            "stderr": out.stderr[-2000:],
        }
    result["wall_seconds"] = round(time.time() - started, 1)
    return result


def trace_of(sid: str) -> list[dict[str, Any]]:
    return list(_get(f"/sessions/{sid}/trace"))


def converse(
    messages: list[str],
    workdir: Path,
    done: Any,
    resume: str | None = None,
    harness_sid: str | None = None,
    max_turns: int = 5,
    cost_before: float = 0.0,
    attachment: Path | None = None,
) -> dict[str, Any]:
    """요청자 대본을 한 턴씩 넣는다. done(trace, 이번 대화 시작 위치)이 참이면 멈춘다.

    `claude -p --resume`의 total_cost_usd는 그 세션의 누적값이라, 턴마다 직전 누적과의 차를 cost_usd로 남긴다.
    """
    queue = list(messages)
    log: list[dict[str, Any]] = []
    start_index = len(trace_of(harness_sid)) if harness_sid else 0
    cumulative = cost_before
    for _ in range(max_turns):
        message = queue.pop(0) if queue else DEFAULT_REPLY
        harness_sid, turn = requester_says(harness_sid, message)
        prompt = f"[세션 {harness_sid}, 턴 {turn}] {message}"
        if attachment is not None and not log:
            prompt += f"\n(첨부 이미지: {attachment})"
        result = claude(prompt, workdir, resume, read_files=attachment is not None)
        resume = result.get("session_id", resume)
        total = float(result.get("total_cost_usd") or cumulative)
        result["cost_usd"] = round(total - cumulative, 6)
        cumulative = total
        log.append(
            {"requester": message, "agent": result.get("result"), "claude": result}
        )
        if done(trace_of(harness_sid), start_index):
            break
    return {"claude_session": resume, "harness_session": harness_sid, "turns": log}


def preview_ok(trace: list[dict[str, Any]], start: int) -> bool:
    return any(
        r["tool"] == "render_preview" and r["output"].get("ok") for r in trace[start:]
    )


def patch_committed(trace: list[dict[str, Any]], start: int) -> bool:
    return any(
        r["tool"] == "apply_patch" and r["output"].get("committed")
        for r in trace[start:]
    )


def render(brief_doc: dict[str, Any], page_doc: dict[str, Any]) -> str:
    """그 시점의 브리프와 디자인 파일로 미리보기를 다시 그린다. 데이터 소스는 data/books.sql이다."""
    import msgspec  # pylint: disable=import-outside-toplevel

    sys.path.insert(0, str(REPO))
    from src.domain.model.brief import Brief  # pylint: disable=import-outside-toplevel
    from src.domain.model.page import EventPage  # pylint: disable=import-outside-toplevel
    from src.infrastructure.sqlite_books import SqliteBookCatalog  # pylint: disable=import-outside-toplevel
    from src.infrastructure.html_renderer import HtmlRenderer  # pylint: disable=import-outside-toplevel

    brief = msgspec.json.decode(json.dumps(brief_doc), type=Brief)
    page = msgspec.json.decode(json.dumps(page_doc), type=EventPage)
    books = SqliteBookCatalog().query(brief.book_query) if brief.book_query else []
    return HtmlRenderer().render(page, brief, books)


def _local(text: str) -> str:
    """산출물에 남는 로컬 절대 경로를 레포 기준 경로로 바꾼다."""
    return text.replace(str(REPO) + "/", "")


def save_run(
    out: Path, run: dict[str, Any], start_index: int = 0, cutoff: int | None = None
) -> None:
    out.mkdir(parents=True, exist_ok=True)
    sid = run["harness_session"]
    lines = []
    for turn in run["turns"]:
        lines += [
            f"**요청자:** {turn['requester']}",
            "",
            f"**에이전트:** {turn['agent']}",
            "",
        ]
    (out / "transcript.md").write_text(_local("\n".join(lines)), encoding="utf-8")
    (out / "claude_runs.json").write_text(
        _local(
            json.dumps(
                [t["claude"] for t in run["turns"]], ensure_ascii=False, indent=2
            )
        ),
        encoding="utf-8",
    )
    meta = {k: run[k] for k in ("claude_session", "harness_session")}
    meta["trace_start"] = start_index
    meta["trace_end"] = cutoff
    (out / "run.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if sid is None:
        return
    src_dir = DATA_DIR / sid
    state = json.loads((src_dir / "state.json").read_text(encoding="utf-8"))
    trace_lines = (src_dir / "trace.jsonl").read_text(encoding="utf-8").splitlines()
    trace_lines = trace_lines[:cutoff] if cutoff is not None else trace_lines
    last = json.loads(trace_lines[-1])
    docs = {}
    for kind in ("brief", "page"):
        version = last[f"{kind}_version"]
        docs[kind] = json.loads(state["blobs"][version]) if version else None
        (out / f"{kind}.json").write_text(
            json.dumps(docs[kind], ensure_ascii=False, indent=2), encoding="utf-8"
        )
    (out / "trace.jsonl").write_text(
        _local("\n".join(trace_lines) + "\n"), encoding="utf-8"
    )
    shutil.copy(src_dir / "state.json", out / "state.json")
    if (src_dir / "checkpoints").is_dir():
        shutil.rmtree(out / "checkpoints", ignore_errors=True)
        shutil.copytree(src_dir / "checkpoints", out / "checkpoints")
    if docs["brief"] and docs["page"]:
        (out / "preview.html").write_text(
            render(docs["brief"], docs["page"]), encoding="utf-8"
        )


def run_s1(runs: int, first: int = 1) -> None:
    def one(idx: int) -> None:
        workdir = Path(tempfile.mkdtemp(prefix="sdh-agent-"))
        run = converse([REQ3, ANS3], workdir, preview_ok)
        save_run(EXAMPLES / "s1_request3" / f"run{idx}", run)
        (EXAMPLES / "s1_request3" / f"run{idx}" / "workdir.txt").write_text(
            str(workdir), encoding="utf-8"
        )

    for idx in range(first, first + runs):
        one(idx)


def run_s2() -> None:
    workdir = Path(tempfile.mkdtemp(prefix="sdh-agent-"))
    run = converse([REQ1, ANS1, ANS1_BANNER], workdir, preview_ok, max_turns=6)
    save_run(EXAMPLES / "s2_request1" / "run1", run)


def run_s5(idx: int = 1) -> None:
    """생성형 AI 시안 이미지를 첨부한 요청. 이미지 속 사실은 근거가 아니어야 한다."""
    workdir = Path(tempfile.mkdtemp(prefix="sdh-agent-"))
    run = converse([REQ_IMG, ANS_IMG], workdir, preview_ok, attachment=MOCKUP)
    save_run(EXAMPLES / "s5_image" / f"run{idx}", run)


def _last_cost(runs: list[dict[str, Any]]) -> float:
    return float(runs[-1]["claude"].get("total_cost_usd") or 0.0) if runs else 0.0


def run_s3s4(base: Path) -> None:
    meta = json.loads((base / "run.json").read_text(encoding="utf-8"))
    workdir = Path((base / "workdir.txt").read_text(encoding="utf-8"))
    base_runs = json.loads((base / "claude_runs.json").read_text(encoding="utf-8"))
    sid = meta["harness_session"]
    start6 = len(trace_of(sid))
    run6 = converse(
        [REQ6],
        workdir,
        patch_committed,
        resume=meta["claude_session"],
        harness_sid=sid,
        max_turns=3,
        cost_before=_last_cost([{"claude": r} for r in base_runs]),
    )
    start7 = len(trace_of(sid))
    save_run(EXAMPLES / "s3_request6" / "run1", run6, start6, start7)
    run7 = converse(
        [REQ7],
        workdir,
        lambda t, s: True,
        resume=run6["claude_session"],
        harness_sid=sid,
        max_turns=1,
        cost_before=_last_cost(run6["turns"]),
    )
    save_run(EXAMPLES / "s4_request7" / "run1", run7, start7)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("scenario", choices=["s1", "s2", "s3s4", "s5", "all"])
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--first", type=int, default=1)
    parser.add_argument("--base", type=Path)
    args = parser.parse_args()
    server = start_server()
    try:
        if args.scenario == "all":
            run_s1(args.runs, args.first)
            run_s2()
            run_s3s4(EXAMPLES / "s1_request3" / "run1")
        elif args.scenario == "s1":
            run_s1(args.runs, args.first)
        elif args.scenario == "s2":
            run_s2()
        elif args.scenario == "s5":
            run_s5(args.first)
        else:
            run_s3s4(args.base)
    finally:
        server.terminate()
        server.wait(timeout=10)


if __name__ == "__main__":
    main()
