"""디자인 시스템이 허용하는 토큰 이름과 레이아웃 어휘."""

import enum


class Tone(enum.StrEnum):
    LIGHT = enum.auto()
    DARK = enum.auto()


class ColorToken(enum.StrEnum):
    SURFACE = "surface"
    SURFACE_SUBTLE = "surface_subtle"
    INK = "ink"
    ACCENT = "accent"
    GOLD = "gold"
    SECTION_BLUEGRAY = "section_bluegray"
    SECTION_BEIGE = "section_beige"
    SECTION_NAVY = "section_navy"
    SECTION_DARKNAVY = "section_darknavy"

    @property
    def tone(self) -> Tone:
        return Tone.DARK if self in _DARK_COLORS else Tone.LIGHT


_DARK_COLORS = frozenset(
    {ColorToken.INK, ColorToken.SECTION_NAVY, ColorToken.SECTION_DARKNAVY}
)


class GradientToken(enum.StrEnum):
    TEAL_MINT = "teal_mint"
    GREEN_LIME = "green_lime"
    ORANGE_YELLOW = "orange_yellow"


class Align(enum.StrEnum):
    LEFT = enum.auto()
    CENTER = enum.auto()


class Emphasis(enum.StrEnum):
    """위계. 강조는 큰 카드, 기본은 일반 카드로 그린다."""

    STRONG = enum.auto()
    NORMAL = enum.auto()


class ListLayout(enum.StrEnum):
    """반복 배치. 접기는 처음에 닫힌 목록이다."""

    LIST = enum.auto()
    COLLAPSE = enum.auto()
