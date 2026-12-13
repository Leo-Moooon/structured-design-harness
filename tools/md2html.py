#!/usr/bin/env python3
"""문서 원고(Markdown)를 A4 인쇄용 HTML 한 파일로 바꾼다. 표준 라이브러리만 쓴다.

    python tools/md2html.py docs/specs/proposal.md      # docs/specs/proposal.html을 쓴다

다루는 문법은 제출 문서가 쓰는 만큼이다: 제목(#, ##, ###), 목록, 표, 인용 블록, 코드 블록,
굵게, 인라인 코드, 링크, mermaid 블록(CDN으로 렌더링), <figure>로 감싼 원본 HTML(SVG 그림).
PDF는 이 HTML을 브라우저에서 A4로 인쇄해 만든다.
"""

import html as H
import re
import sys
from pathlib import Path

CSS = """
:root{--fg:#1d1d1f;--muted:#6e6e73;--line:#d2d2d7;--soft:#f5f5f7;--accent:#0b57d0;--warn:#b26a00;--warnbg:#fff4e0}
*{box-sizing:border-box}
body{margin:0;background:#e9e9ec;color:var(--fg);font-family:"Pretendard","Apple SD Gothic Neo","Noto Sans KR",sans-serif;font-size:10pt;line-height:1.6;word-break:keep-all}
main{width:210mm;margin:16px auto;padding:14mm 12mm;background:#fff;box-shadow:0 1px 4px rgba(0,0,0,.15)}
h1{font-size:16pt;line-height:1.35;margin:0 0 8px}
h2{font-size:12pt;margin:18px 0 6px;padding-bottom:3px;border-bottom:1.5px solid var(--fg)}
p{margin:4px 0}
ul{margin:3px 0 3px 0;padding-left:18px}
li{margin:1px 0}
blockquote ul{margin:0;padding-left:30px}blockquote>ul{list-style:none;padding-left:0}blockquote{margin:6px 0 10px;padding:6px 10px;background:var(--soft);border-left:3px solid var(--accent)}
table{border-collapse:collapse;width:100%;margin:6px 0 8px;font-size:9pt}
th,td{border:1px solid var(--line);padding:3px 6px;vertical-align:top;text-align:left}
th{background:var(--soft)}
a{color:inherit}
code{font-family:ui-monospace,Menlo,monospace;font-size:9pt;background:var(--soft);padding:0 3px;border-radius:3px}
.c{background:var(--warnbg);color:var(--warn);font-weight:700;padding:0 3px;border-radius:3px;font-size:8.5pt}
.mermaid{margin:8px 0;text-align:center}
figure.diagram{margin:8px 0}
figure.diagram svg{width:100%;height:auto;display:block}
pre.code{background:var(--soft);border:1px solid var(--line);border-radius:6px;padding:8px 10px;font-size:8.5pt;line-height:1.45;overflow-x:auto;white-space:pre}
pre.code code{background:none;padding:0}
h3{font-size:10.5pt;margin:12px 0 4px}
hr{border:0;border-top:1px dashed var(--line);margin:20px 0}
.review{border:1.5px dashed var(--warn);background:var(--warnbg);padding:8px 12px;border-radius:6px}
.review h2{border-bottom-color:var(--warn);color:var(--warn);margin-top:0}
.banner{font-size:8.5pt;color:var(--warn);background:var(--warnbg);padding:4px 8px;border-radius:4px;margin-bottom:10px}
@media print{
  @page{size:A4;margin:14mm 12mm}
  body{background:#fff}
  main{width:auto;margin:0;padding:0;box-shadow:none}
  .review,.banner{display:none}
  h2{break-after:avoid}
  tr,figure,.mermaid,blockquote{break-inside:avoid}
  pre.code{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.35}
}
"""


def inline(s: str) -> str:
    s = H.escape(s, quote=False)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', s)
    s = s.replace("&lt;br/&gt;", "<br/>")
    return s


def table(rows):
    cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
    head, body = cells[0], cells[2:]
    out = [
        "<table><thead><tr>"
        + "".join(f"<th>{inline(c)}</th>" for c in head)
        + "</tr></thead><tbody>"
    ]
    for r in body:
        out.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>")
    out.append("</tbody></table>")
    return "".join(out)


def lists(block):
    """block: list of (indent, text). Nested <ul> by indent."""
    out, stack = [], []
    for ind, txt in block:
        lvl = ind // 2
        while len(stack) < lvl + 1:
            out.append("<ul>")
            stack.append(lvl)
        while len(stack) > lvl + 1:
            out.append("</li></ul>")
            stack.pop()
        if out and out[-1] not in ("<ul>",):
            out.append("</li>")
        out.append(f"<li>{inline(txt)}")
    while stack:
        out.append("</li></ul>")
        stack.pop()
    return "".join(out)


def convert(md: str) -> str:
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    lines = md.split("\n")
    out, i = [], 0
    while i < len(lines):
        l = lines[i].rstrip()
        s = l.strip()
        if not s:
            i += 1
            continue
        if s.startswith("<figure"):  # 손으로 그린 SVG 등 원본 HTML 블록은 그대로 통과
            buf = []
            while True:
                buf.append(lines[i])
                if lines[i].strip().startswith("</figure>"):
                    break
                i += 1
            out.append("\n".join(buf))
            i += 1
        elif s.startswith("```mermaid"):
            j = i + 1
            buf = []
            while not lines[j].strip().startswith("```"):
                buf.append(lines[j])
                j += 1
            out.append(
                '<pre class="mermaid">'
                + H.escape("\n".join(buf), quote=False)
                + "</pre>"
            )
            i = j + 1
        elif s.startswith("```"):
            j = i + 1
            buf = []
            while not lines[j].strip().startswith("```"):
                buf.append(lines[j])
                j += 1
            out.append(
                '<pre class="code"><code>'
                + H.escape("\n".join(buf), quote=False)
                + "</code></pre>"
            )
            i = j + 1
        elif s.startswith("### "):
            out.append(f"<h3>{inline(s[4:])}</h3>")
            i += 1
        elif s == "---":
            out.append("<hr/>")
            i += 1
        elif s.startswith("# "):
            out.append(f"<h1>{inline(s[2:])}</h1>")
            i += 1
        elif s.startswith("## "):
            out.append(f"<h2>{inline(s[3:])}</h2>")
            i += 1
        elif s.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(lines[i])
                i += 1
            out.append(table(rows))
        elif s.startswith("> "):
            buf = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                body = lines[i].strip()[1:]
                buf.append(body[1:] if body.startswith(" ") else body)
                i += 1
            items = [re.match(r"^(\s*)- (.*)$", b) for b in buf]
            if buf and all(items):
                inner = lists([(len(m.group(1)), m.group(2)) for m in items])
            else:
                inner = "<br/>".join(inline(b.strip()) for b in buf)
            out.append("<blockquote>" + inner + "</blockquote>")
        elif re.match(r"^\s*(-|\d+\.) ", l):
            ordered = bool(re.match(r"^\s*\d+\. ", l))
            block = []
            while i < len(lines) and re.match(r"^\s*(-|\d+\.) ", lines[i]):
                m = re.match(r"^(\s*)(-|\d+\.) (.*)$", lines[i])
                block.append((len(m.group(1)), m.group(3)))
                i += 1
            html = lists(block)
            if ordered:
                html = html.replace("<ul>", "<ol>", 1)
                html = html[: html.rfind("</ul>")] + "</ol>"
            out.append(html)
        else:
            out.append(f"<p>{inline(s)}</p>")
            i += 1
    return "\n".join(out)


def main():
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_suffix(".html")
    md = src.read_text(encoding="utf-8")
    title = next(
        (l[2:].split(":")[0].strip() for l in md.splitlines() if l.startswith("# ")),
        "문서",
    )
    body = convert(md)
    doc = f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{H.escape(title)}</title>
<style>{CSS}</style></head>
<body><main>
{body}
</main>
<script src="https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.min.js" integrity="sha384-WmdflGW9aGfoBdHc4rRyWzYuAjEmDwMdGdiPNacbwfGKxBW/SO6guzuQ76qjnSlr" crossorigin="anonymous"></script>
<script>mermaid.initialize({{startOnLoad:true,theme:"neutral",securityLevel:"strict",fontFamily:"Apple SD Gothic Neo, Noto Sans KR, sans-serif"}});</script>
</body></html>"""
    dst.write_text(doc, encoding="utf-8")
    print(dst)


if __name__ == "__main__":
    main()
