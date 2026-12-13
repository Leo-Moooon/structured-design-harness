"""자유 문구 속 사실 주장(날짜, 시각, 인원, 수)이 브리프 값에서 나오는지 본다."""

import datetime as dt
import re
from collections import Counter

from src.domain.model.brief import Brief
from src.domain.service.normalize import extract

_DIGITS = re.compile(r"\d+")


def brief_dates(brief: Brief) -> set[dt.date]:
    dates = {brief.announce_date, brief.ship_date}
    if brief.period is not None:
        dates |= {brief.period.start, brief.period.end}
    if brief.book_query is not None:
        dates.add(brief.book_query.freeze_date)
    return {d for d in dates if d is not None}


def brief_numbers(brief: Brief) -> set[int]:
    """문구에 그대로 써도 되는 수: 목록 길이, 연도, 인원, 날짜의 연월일, 경품 이름과 조건 속 수."""
    numbers = {p.winners for p in brief.prizes}
    query = brief.book_query
    if query is not None:
        numbers.add(query.limit)
        if query.year is not None:
            numbers.add(query.year)
    for day in brief_dates(brief):
        numbers |= {day.year, day.month, day.day}
    for prize in brief.prizes:
        for text in (prize.name, prize.condition or ""):
            numbers |= {int(n) for n in _DIGITS.findall(text)}
    return numbers


def unsupported(
    text: str, brief: Brief, today: dt.date, extra: set[int] | None = None
) -> list[str]:
    """브리프에서 나오지 않는 주장 목록. 비어 있으면 통과다."""
    found = extract(text, today)
    dates = brief_dates(brief)
    winners = {p.winners for p in brief.prizes}
    allowed = brief_numbers(brief) | (extra or set())
    bad: list[str] = [
        f"{d.year}.{d.month:02d}.{d.day:02d}" for d in found.dates if d not in dates
    ]
    bad += [f"{t}(시각)" for t in found.times]
    bad += [f"{c}명" for c in found.counts if c not in winners]
    plain = Counter(found.numbers) - Counter(found.counts)
    bad += [str(n) for n in sorted(plain) if n not in allowed]
    return list(dict.fromkeys(bad))
