"""시연 결과 요약. examples/의 회차별 산출물에서 지표를 모아 examples/summary.md를 쓴다."""

import json
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
EXAMPLES = REPO / "examples"


def load(run: Path) -> dict[str, Any]:
    meta = json.loads((run / "run.json").read_text(encoding="utf-8"))
    trace = [
        json.loads(line)
        for line in (run / "trace.jsonl").read_text(encoding="utf-8").splitlines()
        if line
    ]
    claude = json.loads((run / "claude_runs.json").read_text(encoding="utf-8"))
    return {
        "meta": meta,
        "trace": trace[meta.get("trace_start", 0) :],
        "full_trace": trace,
        "claude": claude,
    }


def signature(page: dict[str, Any]) -> str:
    parts = []
    for section in page["sections"]:
        blocks = []
        for block in section["blocks"]:
            if block["type"] == "rank_feature":
                blocks.append(f"feature{block['rank']}")
            elif block["type"] in ("rank_grid", "rank_list"):
                extra = (
                    block.get("columns", "")
                    if block["type"] == "rank_grid"
                    else block.get("layout", "collapse")
                )
                blocks.append(
                    f"{block['type']}{block['first_rank']}-{block['last_rank']}:{extra}"
                )
            else:
                blocks.append(block["type"])
        parts.append(f"{section['role']}[{', '.join(blocks)}]")
    return " / ".join(parts)


def metrics(data: dict[str, Any]) -> dict[str, Any]:
    trace = data["trace"]
    claude = data["claude"]
    usage = [c.get("usage", {}) for c in claude]
    patches = [r for r in trace if r["tool"] == "apply_patch"]
    pages = [r for r in trace if r["tool"] == "validate_page"]
    rules = sorted({rule for r in trace for rule in r["violation_rules"]})
    return {
        "requester_turns": len(claude),
        "agent_turns": sum(c.get("num_turns", 0) for c in claude),
        "tool_calls": len(trace),
        "validate_page": len(pages),
        "first_page_ok": pages[0]["output"].get("ok") if pages else None,
        "patches": len(patches),
        "patches_committed": sum(1 for r in patches if r["output"].get("committed")),
        "rules": rules,
        "cost_usd": round(sum(c.get("cost_usd", 0) for c in claude), 3),
        "wall_seconds": round(sum(c.get("wall_seconds", 0) for c in claude), 1),
        "input_tokens": sum(
            u.get("input_tokens", 0)
            + u.get("cache_read_input_tokens", 0)
            + u.get("cache_creation_input_tokens", 0)
            for u in usage
        ),
        "output_tokens": sum(u.get("output_tokens", 0) for u in usage),
        "models": sorted({m for c in claude for m in c.get("modelUsage", {})}),
        "preview_ok": _last_ok(trace, "render_preview"),
    }


def _last_ok(trace: list[dict[str, Any]], tool: str) -> bool | None:
    """그 도구를 부르지 않았으면 None(해당 없음)."""
    calls = [r for r in trace if r["tool"] == tool]
    return bool(calls[-1]["output"].get("ok")) if calls else None


def _yes_no(value: bool | None) -> str:
    return "해당 없음" if value is None else ("예" if value else "아니오")


def diff_paths(before: Any, after: Any, path: str = "") -> list[str]:
    if isinstance(before, dict) and isinstance(after, dict):
        out: list[str] = []
        for key in sorted(set(before) | set(after)):
            out += diff_paths(
                before.get(key, "<없음>"), after.get(key, "<없음>"), f"{path}/{key}"
            )
        return out
    if isinstance(before, list) and isinstance(after, list):
        out = []
        for idx in range(max(len(before), len(after))):
            b = before[idx] if idx < len(before) else "<없음>"
            a = after[idx] if idx < len(after) else "<없음>"
            out += diff_paths(b, a, f"{path}/{idx}")
        return out
    return [] if before == after else [path or "/"]


def locality(run: Path, data: dict[str, Any]) -> dict[str, list[str]]:
    state = json.loads((run / "state.json").read_text(encoding="utf-8"))
    blobs = state["blobs"]
    start = data["meta"]["trace_start"]
    before = data["full_trace"][start - 1]
    after = data["full_trace"][-1]
    out = {}
    for kind in ("brief", "page"):
        b, a = before[f"{kind}_version"], after[f"{kind}_version"]
        out[kind] = (
            diff_paths(json.loads(blobs[b]), json.loads(blobs[a])) if b and a else []
        )
    return out


def row(name: str, m: dict[str, Any]) -> str:
    return (
        f"| {name} | {m['requester_turns']} | {m['agent_turns']} | {m['tool_calls']} | {m['validate_page']} | "
        f"{_yes_no(m['first_page_ok'])} | {m['patches_committed']}/{m['patches']} | "
        f"{m['wall_seconds']} | {m['cost_usd']} | {m['input_tokens']:,} / {m['output_tokens']:,} | "
        f"{_yes_no(m['preview_ok'])} |"
    )


def main() -> None:
    lines = [
        "# 시연 결과 요약",
        "",
        "`tools/summarize_demo.py`가 만든다. 비용과 토큰은 `claude -p`의 JSON 출력에서 읽었다. "
        "비용은 턴마다 누적값의 증가분(cost_usd)을 더했다. 도구 호출은 하네스 추적 로그의 줄 수다(조회 포함).",
        "",
    ]
    header = (
        "| 회차 | 요청자 턴 | 에이전트 턴 | 도구 호출 | validate_page | 첫 페이지 통과 | 패치 반영/시도 | 걸린 시간(초) "
        "| 비용(USD) | 입력/출력 토큰 | 미리보기 통과 |\n|---|---|---|---|---|---|---|---|---|---|---|"
    )
    models: set[str] = set()

    s1 = sorted((EXAMPLES / "s1_request3").glob("run*"))
    if s1:
        lines += ["## S1. 요청 3 반복 생성", "", header]
        sigs = []
        for run in s1:
            data = load(run)
            m = metrics(data)
            models.update(m["models"])
            lines.append(row(run.name, m))
            sigs.append(
                signature(json.loads((run / "page.json").read_text(encoding="utf-8")))
            )
        lines += ["", "섹션 구성(회차별):", ""]
        lines += [f"- {run.name}: `{sig}`" for run, sig in zip(s1, sigs, strict=True)]
        lines += ["", f"서로 다른 구성 수: {len(set(sigs))} / {len(sigs)}", ""]
        rules = sorted({r for run in s1 for r in metrics(load(run))["rules"]})
        lines += [f"생성 중 기록된 위반 규칙: {', '.join(rules) or '없음'}", ""]

    for folder, title in (
        ("s2_request1", "S2. 요청 1 (사실 보존, 되묻기)"),
        ("s3_request6", "S3. 요청 6 (국소 수정)"),
        ("s4_request7", "S4. 요청 7 (거절)"),
    ):
        run = EXAMPLES / folder / "run1"
        if not (run / "run.json").exists():
            continue
        data = load(run)
        m = metrics(data)
        models.update(m["models"])
        lines += [
            f"## {title}",
            "",
            header,
            row("run1", m),
            "",
            f"기록된 위반 규칙: {', '.join(m['rules']) or '없음'}",
            "",
        ]
        if folder in ("s3_request6", "s4_request7"):
            lines += ["패치 시도:", ""]
            for r in data["trace"]:
                if r["tool"] != "apply_patch":
                    continue
                out = r["output"]
                if out.get("committed"):
                    lines.append(
                        f"- 반영: {', '.join(f'`{p}`' for p in out['changed_paths'])} (scope: {', '.join(r['input']['scope'])})"
                    )
                else:
                    refused = ", ".join(
                        v["rule"] for v in out.get("new_violations", [])
                    )
                    lines.append(f"- 거부: {refused}")
            lines.append("")
        if folder == "s3_request6":
            changed = locality(run, data)
            lines += [
                "바뀐 경로(전후 diff, 목록 중간 삽입은 뒤 항목이 밀려 여러 경로로 보인다):",
                "",
            ]
            lines += [f"- brief `{p}`" for p in changed["brief"]] + [
                f"- page `{p}`" for p in changed["page"]
            ]
            lines.append("")
        if folder == "s4_request7":
            changed = locality(run, data)
            lines += [
                f"바뀐 경로 수: brief {len(changed['brief'])}, page {len(changed['page'])}",
                "",
            ]
    lines += [f"모델: {', '.join(sorted(models))}", ""]
    (EXAMPLES / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
