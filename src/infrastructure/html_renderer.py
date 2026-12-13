"""디자인 파일을 모바일 웹뷰 폭의 HTML로 그린다. 기준 화면이며 결정론적이다.

요청자가 확인하지 않은 추론 값(brief.inferred)은 값 대신 '(확인 전)'으로 그린다.
"""

import datetime as dt
import html
from typing import Any

import msgspec

from src.domain.model.book import BookItem
from src.domain.model.brief import Brief
from src.domain.model.component import (
    BriefRef,
    Button,
    ButtonVariant,
    Heading,
    InfoList,
    LinkBanner,
    Notice,
    PrizeCard,
    RankFeature,
    RankGrid,
    RankList,
)
from src.domain.model.page import Block, EventPage, Section
from src.domain.model.token import ColorToken, GradientToken, ListLayout
from src.domain.service.refs import TEMPLATE, resolve

COLORS: dict[ColorToken, str] = {
    ColorToken.SURFACE: "#ffffff",
    ColorToken.SURFACE_SUBTLE: "#f4f5f7",
    ColorToken.INK: "#1b1d22",
    ColorToken.ACCENT: "#ffd23f",
    ColorToken.GOLD: "#c9a227",
    ColorToken.SECTION_BLUEGRAY: "#e9eef5",
    ColorToken.SECTION_BEIGE: "#f6efe4",
    ColorToken.SECTION_NAVY: "#22315a",
    ColorToken.SECTION_DARKNAVY: "#121a33",
}
GRADIENTS: dict[GradientToken, str] = {
    GradientToken.TEAL_MINT: "linear-gradient(90deg,#1aa39a,#8fe3c8)",
    GradientToken.GREEN_LIME: "linear-gradient(90deg,#2f9e44,#c0eb75)",
    GradientToken.ORANGE_YELLOW: "linear-gradient(90deg,#f76707,#ffd43b)",
}

_CSS = """
*{box-sizing:border-box}body{margin:0;background:#e5e7eb;font-family:"Apple SD Gothic Neo","Noto Sans KR",sans-serif;color:#1b1d22}
.page{max-width:420px;margin:0 auto;background:#fff}
.hero{padding:40px 20px;background:linear-gradient(160deg,#22315a,#5b7fb5);color:#fff}
.hero .eyebrow{font-size:13px;opacity:.85}.hero h1{margin:6px 0;font-size:26px;line-height:1.3}.hero p{margin:0;font-size:14px;opacity:.9}
section{padding:28px 20px}section.dark{color:#fff}
.heading{margin-bottom:16px}.heading.center{text-align:center}.heading .eyebrow{font-size:12px;font-weight:700;opacity:.7}
.heading h2{margin:4px 0;font-size:20px}.heading p{margin:0;font-size:13px;opacity:.75}
.cover{border-radius:6px;aspect-ratio:2/3;display:flex;align-items:flex-end;padding:6px;color:#fff;font-size:11px;font-weight:700}
.feature{display:flex;gap:14px;padding:14px;border-radius:12px;background:rgba(0,0,0,.04);margin-bottom:16px}
.feature .cover{width:110px;flex:none}.feature .rank{font-size:28px;font-weight:800}.feature .t{font-weight:700;font-size:16px}
.feature .a,.item .a{font-size:12px;opacity:.7}.feature .b{font-size:13px;margin-top:6px}
.grid{display:grid;gap:12px;margin-bottom:16px}.grid>*{min-width:0}.item .t{font-size:13px;font-weight:600;margin-top:4px}
details{border:1px solid rgba(0,0,0,.1);border-radius:10px;padding:10px 12px}summary{font-weight:700;font-size:14px;cursor:pointer}
ol.rows{margin:8px 0 0;padding:0;list-style:none}ol.rows li{display:flex;gap:10px;padding:6px 0;border-top:1px solid rgba(0,0,0,.06);font-size:13px}
ol.rows .r{width:28px;font-weight:700}
dl{display:grid;grid-template-columns:auto 1fr;gap:6px 12px;font-size:14px;margin:0 0 16px}dt{font-weight:700}dd{margin:0}
.prize{border-radius:12px;background:#fff;color:#1b1d22;padding:14px;margin-bottom:12px;box-shadow:0 1px 3px rgba(0,0,0,.08)}
.prize .n{font-weight:700;font-size:16px}.prize .c{font-size:13px;opacity:.75}.prize .w{font-size:13px;font-weight:700;color:#d9480f}
.btn{display:block;text-align:center;padding:14px;border-radius:10px;font-weight:700;margin-top:8px}
.btn.solid{background:#1b1d22;color:#fff}.btn.inverse{background:#fff;color:#1b1d22}
.notice h3{font-size:14px;margin:0 0 6px}.notice ul{margin:0 0 12px;padding-left:18px;font-size:12px;line-height:1.7;opacity:.8}
.banner{display:block;border-radius:12px;padding:18px;color:#fff;font-weight:700}.banner small{display:block;font-weight:400;opacity:.9}
"""


class HtmlRenderer:
    def render(self, page: EventPage, brief: Brief, books: list[BookItem]) -> str:
        ctx = _Ctx(msgspec.to_builtins(brief), {b.rank: b for b in books})
        hero = page.hero
        parts = [
            '<div class="hero">',
            _opt("div", "eyebrow", ctx.text(hero.eyebrow)),
            f"<h1>{ctx.text(hero.title)}</h1>",
            _opt("p", "", ctx.text(hero.subtitle)),
            "</div>",
            *(_section(section, ctx) for section in page.sections),
        ]
        body = "".join(parts)
        return (
            '<!doctype html><html lang="ko"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{html.escape(page.title)}</title><style>{_CSS}</style></head>"
            f'<body><main class="page">{body}</main></body></html>'
        )


UNCONFIRMED = "(확인 전)"


class _Ctx:
    def __init__(self, brief: dict[str, Any], books: dict[int, BookItem]) -> None:
        self.brief = brief
        self.books = books
        self.inferred: list[str] = list(brief.get("inferred") or [])

    def value(self, path: str) -> str:
        if self._masked(path):
            return UNCONFIRMED
        return _format(resolve(self.brief, path))

    def _masked(self, path: str) -> bool:
        return any(
            field == path
            or field.startswith((f"{path}.", f"{path}["))
            or path.startswith((f"{field}.", f"{field}["))
            for field in self.inferred
        )

    def text(self, value: str | None) -> str:
        if not value:
            return ""
        parts: list[str] = []
        last = 0
        for match in TEMPLATE.finditer(value):
            parts.append(html.escape(value[last : match.start()]))
            parts.append(html.escape(self.value(match.group(1))))
            last = match.end()
        parts.append(html.escape(value[last:]))
        return "".join(parts)

    def book(self, rank: int) -> BookItem:
        return self.books.get(
            rank, BookItem(rank=rank, title=f"{rank}위 도서", author="", cover_hue=210)
        )


def _format(value: Any) -> str:
    if value is None:
        return "(값 없음)"
    if isinstance(value, dict) and {"start", "end"} <= value.keys():
        return f"{_format(value['start'])} ~ {_format(value['end'])}"
    if isinstance(value, dict) and "name" in value:
        return str(value["name"])
    if isinstance(value, str):
        try:
            day = dt.date.fromisoformat(value)
        except ValueError:
            return value
        return f"{day.year}.{day.month:02d}.{day.day:02d}"
    return str(value)


def _opt(tag: str, cls: str, inner: str) -> str:
    if not inner:
        return ""
    attr = f' class="{cls}"' if cls else ""
    return f"<{tag}{attr}>{inner}</{tag}>"


def _section(section: Section, ctx: _Ctx) -> str:
    tone = "dark" if section.background.tone == "dark" else ""
    heading = _heading(section.heading, ctx) if section.heading else ""
    blocks = "".join(_block(block, ctx) for block in section.blocks)
    style = f"background:{COLORS[section.background]}"
    return f'<section class="{tone}" data-role="{section.role}" style="{style}">{heading}{blocks}</section>'


def _heading(heading: Heading, ctx: _Ctx) -> str:
    return (
        f'<div class="heading {heading.align}">'
        + _opt("div", "eyebrow", ctx.text(heading.eyebrow))
        + f"<h2>{ctx.text(heading.title)}</h2>"
        + _opt("p", "", ctx.text(heading.subtitle))
        + "</div>"
    )


def _cover(book: BookItem) -> str:
    return f'<div class="cover" style="background:hsl({book.cover_hue},45%,45%)">{book.rank}</div>'


def _block(block: Block, ctx: _Ctx) -> str:  # noqa: PLR0911
    if isinstance(block, RankFeature):
        book = ctx.book(block.rank)
        return (
            f'<div class="feature">{_cover(book)}<div><div class="rank">{block.rank}</div>'
            f'<div class="t">{html.escape(book.title)}</div><div class="a">{html.escape(book.author)}</div>'
            + _opt("div", "b", ctx.text(block.blurb))
            + "</div></div>"
        )
    if isinstance(block, RankGrid):
        items = "".join(
            f'<div class="item">{_cover(b)}<div class="t">{html.escape(b.title)}</div>'
            f'<div class="a">{html.escape(b.author)}</div></div>'
            for b in (ctx.book(r) for r in range(block.first_rank, block.last_rank + 1))
        )
        return f'<div class="grid" style="grid-template-columns:repeat({block.columns},1fr)">{items}</div>'
    if isinstance(block, RankList):
        rows = "".join(
            f'<li><span class="r">{b.rank}</span><span>{html.escape(b.title)} · {html.escape(b.author)}</span></li>'
            for b in (ctx.book(r) for r in range(block.first_rank, block.last_rank + 1))
        )
        listing = f'<ol class="rows">{rows}</ol>'
        if block.layout == ListLayout.COLLAPSE:
            return f"<details><summary>{block.first_rank}~{block.last_rank}위 펼쳐 보기</summary>{listing}</details>"
        return listing
    if isinstance(block, InfoList):
        rows = "".join(
            f"<dt>{ctx.text(item.label)}</dt><dd>"
            + (
                html.escape(ctx.value(item.value.path))
                if isinstance(item.value, BriefRef)
                else ctx.text(item.value)
            )
            + "</dd>"
            for item in block.items
        )
        return f"<dl>{rows}</dl>"
    if isinstance(block, PrizeCard):
        base = block.prize.path
        if not isinstance(resolve(ctx.brief, base), dict):
            return '<div class="prize"><div class="n">(경품 없음)</div></div>'
        has_condition = resolve(ctx.brief, f"{base}.condition") is not None
        condition = ctx.value(f"{base}.condition") if has_condition else ""
        return (
            f'<div class="prize"><div class="n">{html.escape(ctx.value(f"{base}.name"))}</div>'
            f"{_opt('div', 'c', html.escape(condition))}"
            f'<div class="w">{html.escape(ctx.value(f"{base}.winners"))}명</div></div>'
        )
    if isinstance(block, Button):
        cls = "inverse" if block.variant == ButtonVariant.INVERSE else "solid"
        return f'<a class="btn {cls}" data-action="{block.action}">{ctx.text(block.label)}</a>'
    if isinstance(block, Notice):
        return (
            '<div class="notice">'
            + "".join(
                f"<h3>{ctx.text(g.title)}</h3><ul>"
                + "".join(f"<li>{ctx.text(line)}</li>" for line in g.lines)
                + "</ul>"
                for g in block.groups
            )
            + "</div>"
        )
    assert isinstance(block, LinkBanner)
    return (
        f'<a class="banner" data-action="{block.action}" style="background:{GRADIENTS[block.gradient]}">'
        + _opt("small", "", ctx.text(block.eyebrow))
        + f"{ctx.text(block.title)}</a>"
    )
