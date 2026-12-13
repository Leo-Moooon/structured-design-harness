"""문장에서 날짜, 기간, 수를 뽑아 값으로 정규화한다. 근거 검사와 문구 검사가 함께 쓴다."""

import datetime as dt
import re

from msgspec import Struct

_YMD = r"(?P<y>\d{4})\s*(?:[./-]|년)\s*(?P<m>\d{1,2})\s*(?:[./-]|월)\s*(?P<d>\d{1,2})\s*일?"
_MD = r"(?P<m2>\d{1,2})\s*(?:[./]|월)\s*(?P<d2>\d{1,2})\s*일?"
_DATE = re.compile(rf"(?<![\d.])(?:{_YMD}|{_MD})(?![\d])")
_DAY_ONLY = re.compile(r"\s*(?P<d>\d{1,2})\s*일")
_RANGE_SEP = re.compile(r"\s*(?:~|～|-|–|부터)\s*")
_TIME = re.compile(r"(?<!\d)\d{1,2}:\d{2}(?!\d)")
_NUMBER = re.compile(r"(?<!\d)\d{1,3}(?:,\d{3})+(?!\d)|(?<!\d)\d+(?!\d)")
_PII = (
    (
        re.compile(r"(?<!\d)(?:\+82[-\s]?|0)1[016789][-\s.]?\d{3,4}[-\s.]?\d{4}(?!\d)"),
        "[전화번호]",
    ),
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[이메일]"),
)

_NATIVE = {
    "한": 1,
    "두": 2,
    "세": 3,
    "네": 4,
    "다섯": 5,
    "여섯": 6,
    "일곱": 7,
    "여덟": 8,
    "아홉": 9,
}
_NATIVE_TENS = {"열": 10, "스물": 20, "스무": 20, "서른": 30, "마흔": 40, "쉰": 50}
_SINO_DIGIT = dict(zip("일이삼사오육칠팔구", range(1, 10), strict=True))
_SINO_UNIT = {"십": 10, "백": 100, "천": 1000}
_PEOPLE = r"\s*명"
_WORD_NUMBER = re.compile(
    r"(?<![가-힣])(?P<word>(?:열|스물|스무|서른|마흔|쉰)?(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉)?"
    r"|[일이삼사오육칠팔구십백천]+)" + _PEOPLE
)


class DateMention(Struct, frozen=True, kw_only=True):
    """문장 속 날짜 하나. 연도가 없으면 기준일에 가장 가까운 해로 푼다."""

    year: int | None
    month: int
    day: int
    start: int
    end: int

    def resolve(self, today: dt.date) -> dt.date | None:
        if self.year is not None:
            return _date(self.year, self.month, self.day)
        candidates = [
            d
            for y in (today.year - 1, today.year, today.year + 1)
            if (d := _date(y, self.month, self.day)) is not None
        ]
        return min(candidates, key=lambda d: abs((d - today).days), default=None)


class Extracted(Struct, frozen=True, kw_only=True):
    dates: list[dt.date]
    ranges: list[tuple[dt.date, dt.date]]
    numbers: list[int]
    counts: list[int]
    times: list[str]
    years: list[int]


def extract(text: str, today: dt.date) -> Extracted:
    """날짜, 기간, 시각을 먼저 떼어 내고 남은 수를 센다. 날짜 속 숫자는 수로 세지 않는다."""
    mentions = _mentions(text)
    dates: list[dt.date] = []
    ranges: list[tuple[dt.date, dt.date]] = []
    spans: list[tuple[int, int]] = []
    years: list[int] = []
    for idx, mention in enumerate(mentions):
        day = mention.resolve(today)
        spans.append((mention.start, mention.end))
        if mention.year is not None:
            years.append(mention.year)
        if day is None:
            continue
        dates.append(day)
        end = _range_end(text, mention, mentions[idx + 1 :], day)
        if end is not None:
            ranges.append((day, end[0]))
            if end[0] not in dates:
                dates.append(end[0])
            spans.append(end[1])
    rest = _blank(text, spans)
    times = _TIME.findall(rest)
    rest = _TIME.sub(" ", rest)
    numbers: list[int] = []
    counts: list[int] = []
    for match in _NUMBER.finditer(rest):
        value = int(match.group(0).replace(",", ""))
        numbers.append(value)
        if re.match(_PEOPLE, rest[match.end() :]):
            counts.append(value)
        if 1900 <= value <= 2100:
            years.append(value)
    for match in _WORD_NUMBER.finditer(rest):
        value = _word_value(match.group("word"))
        if value:
            numbers.append(value)
            counts.append(value)
    return Extracted(
        dates=dates,
        ranges=ranges,
        numbers=numbers,
        counts=counts,
        times=times,
        years=years,
    )


def quote_in(quote: str, text: str) -> bool:
    """구절이 원문에 그대로 있는지. 공백은 무시하고, 숫자 중간에서 끊긴 구절은 인정하지 않는다."""
    needle, hay = _squash(quote), _squash(text)
    if not needle:
        return False
    start = hay.find(needle)
    while start != -1:
        end = start + len(needle)
        cut_before = start > 0 and hay[start - 1].isdigit() and needle[0].isdigit()
        cut_after = end < len(hay) and hay[end].isdigit() and needle[-1].isdigit()
        if not cut_before and not cut_after:
            return True
        start = hay.find(needle, start + 1)
    return False


def mask_pii(text: str) -> str:
    for pattern, label in _PII:
        text = pattern.sub(label, text)
    return text


def _mentions(text: str) -> list[DateMention]:
    out: list[DateMention] = []
    for match in _DATE.finditer(text):
        if match.group("y"):
            year, month, day = (int(match.group(k)) for k in ("y", "m", "d"))
            out.append(
                DateMention(
                    year=year,
                    month=month,
                    day=day,
                    start=match.start(),
                    end=match.end(),
                )
            )
        else:
            month, day = int(match.group("m2")), int(match.group("d2"))
            out.append(
                DateMention(
                    year=None,
                    month=month,
                    day=day,
                    start=match.start(),
                    end=match.end(),
                )
            )
    return out


def _range_end(
    text: str, first: DateMention, later: list[DateMention], start: dt.date
) -> tuple[dt.date, tuple[int, int]] | None:
    sep = _RANGE_SEP.match(text, first.end)
    if sep is None:
        return None
    if later and later[0].start == sep.end():
        nxt = later[0]
        if nxt.year is not None:
            end = nxt.resolve(start)
        else:
            end = _date(start.year, nxt.month, nxt.day)
            if end is not None and end < start:
                end = _date(start.year + 1, nxt.month, nxt.day)
        return None if end is None else (end, (nxt.start, nxt.end))
    day_only = _DAY_ONLY.match(text, sep.end())
    if day_only is None:
        return None
    end = _date(start.year, start.month, int(day_only.group("d")))
    if end is None:
        return None
    return end, (day_only.start(), day_only.end())


def _blank(text: str, spans: list[tuple[int, int]]) -> str:
    chars = list(text)
    for start, end in spans:
        for idx in range(start, end):
            chars[idx] = " "
    return "".join(chars)


def _word_value(word: str) -> int:
    """고유어를 먼저 읽는다. '일곱'처럼 한자어 숫자 글자로 시작하는 고유어가 있기 때문이다."""
    if not word:
        return 0
    total, rest = 0, word
    for tens, value in _NATIVE_TENS.items():
        if rest.startswith(tens):
            total, rest = value, rest[len(tens) :]
            break
    if rest in _NATIVE or (total and not rest):
        return total + _NATIVE.get(rest, 0)
    if all(char in _SINO_DIGIT or char in _SINO_UNIT for char in word):
        return _sino_value(word)
    return 0


def _sino_value(word: str) -> int:
    total, digit = 0, 0
    for char in word:
        if char in _SINO_DIGIT:
            digit = _SINO_DIGIT[char]
        else:
            total += (digit or 1) * _SINO_UNIT[char]
            digit = 0
    return total + digit


def _date(year: int, month: int, day: int) -> dt.date | None:
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text)
