"""Парсер дат из свободного ввода (ТЗ §8.3) — детерминированный, на регулярных выражениях.

Поддерживает:
- "18:00" (сегодня), "завтра 11:00", "послезавтра 10:00", "25.12 10:00", "25.12.2026 10:00"
- "25.12 10:00-11:30" (интервал)
- "каждый день в 8:00", "каждую среду в 17:00", "по пн, ср, пт в 19:00",
- "каждую среду 17:00 до 27.12.2026", "каждые 2 недели по вторникам в 19:00",
- "каждое 15-е в 12:00"
"""
import re
from dataclasses import dataclass
from datetime import date, timedelta

WD_MAP = {
    "пн": 1, "понедельник": 1, "понедельник": 1,
    "вт": 2, "вторник": 2,
    "ср": 3, "среда": 3, "среду": 3, "среды": 3,
    "чт": 4, "четверг": 4,
    "пт": 5, "пятница": 5, "пятницу": 5,
    "сб": 6, "суббота": 6, "субботу": 6,
    "вс": 7, "воскресенье": 7, "воскресенья": 7,
}

RE_TIME = re.compile(r"(\d{1,2}):(\d{2})")
RE_DATE = re.compile(r"(\d{1,2})\.(\d{1,2})(?:\.(\d{4}))?")


@dataclass
class ParsedRule:
    kind: str  # single | recurring
    date: str | None = None  # YYYY-MM-DD
    start: str | None = None
    end: str | None = None
    freq: str | None = None  # DAILY|WEEKLY|MONTHLY
    interval: int = 1
    weekdays: list[int] | None = None
    start_date: str | None = None
    until: str | None = None


def _iso(y: int, m: int, d: int) -> str:
    return f"{y:04d}-{m:02d}-{d:02d}"


def _parse_date(s: str, today: date) -> date | None:
    s = s.lower()
    if "послезавтра" in s:
        return today + timedelta(days=2)
    if "завтра" in s:
        return today + timedelta(days=1)
    if "сегодня" in s:
        return today
    m = RE_DATE.search(s)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3) or today.year)
        try:
            return date(y, mo, d)
        except ValueError:
            return None
    return None


def _find_weekdays(s: str) -> list[int]:
    found: list[int] = []
    for name, wd in WD_MAP.items():
        if name in s and wd not in found:
            found.append(wd)
    return found


def _next_match(today: date, wds: list[int]) -> date:
    d = today
    for _ in range(8):
        if d.isoweekday() in wds:
            return d
        d += timedelta(days=1)
    return today


def parse_when(raw: str, today: date | None = None) -> ParsedRule | None:
    """Разбирает строку «когда». Возвращает ParsedRule или None, если не распознали."""
    today = today or date.today()
    s = " " + raw.lower().replace(",", " ").replace("  ", " ").strip() + " "

    tm = RE_TIME.search(s)
    if not tm:
        return None
    hh, mm = int(tm.group(1)), int(tm.group(2))
    if hh > 23 or mm > 59:
        return None
    start = f"{hh:02d}:{mm:02d}"

    # интервал "10:00-11:30"
    end = None
    range_m = re.search(r"(\d{1,2}):(\d{2})\s*[-–]\s*(\d{1,2}):(\d{2})", s)
    if range_m:
        eh, em = int(range_m.group(3)), int(range_m.group(4))
        if eh <= 23 and em <= 59:
            end = f"{eh:02d}:{em:02d}"

    until = None
    um = RE_DATE.search(s.split("до", 1)[1]) if "до" in s else None
    if um:
        d, mo, y = int(um.group(1)), int(um.group(2)), int(um.group(3) or today.year + (1 if um.group(3) is None else 0))
        try:
            until = _iso(y, mo, d)
        except ValueError:
            until = None

    # monthly: "каждое 15-е"
    month_m = re.search(r"каждое\s+(\d{1,2})", s)
    # interval: "каждые 2 недели/дня"
    iv_m = re.search(r"каждые\s+(\d+)\s*(недел|дн)", s)
    interval = int(iv_m.group(1)) if iv_m else 1

    wds = _find_weekdays(s)

    if "каждый день" in s or "ежедневно" in s:
        return ParsedRule(
            kind="recurring", freq="DAILY", interval=interval,
            start=start, end=end, start_date=_iso(today.year, today.month, today.day), until=until,
        )

    if "кажд" in s or "по " in s:
        if month_m and not wds:
            day_n = int(month_m.group(1))
            if not (1 <= day_n <= 31):
                return None
            return ParsedRule(
                kind="recurring", freq="MONTHLY", interval=interval,
                start=start, end=end, start_date=_iso(today.year, today.month, day_n), until=until,
            )
        if not wds:
            return None
        # первый такой день недели, начиная с today
        first = _next_match(today, wds)
        return ParsedRule(
            kind="recurring", freq="WEEKLY", interval=interval, weekdays=wds,
            start=start, end=end, start_date=_iso(first.year, first.month, first.day), until=until,
        )

    # единичное событие
    d = _parse_date(s, today)
    if d is None:
        return None
    return ParsedRule(kind="single", date=_iso(d.year, d.month, d.day), start=start, end=end)