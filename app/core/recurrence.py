"""Логика повторяемости событий (ТЗ §6): правило хранится, вхождения вычисляются на лету."""
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

WEEKDAYS_ISO = {1: "пн", 2: "вт", 3: "ср", 4: "чт", 5: "пт", 6: "сб", 7: "вс"}
WD_ACC = {1: "понедельник", 2: "вторник", 3: "среду", 4: "четверг", 5: "пятницу", 6: "субботу", 7: "воскресенье"}
MONTHS_GEN = [
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
]


@dataclass
class Occurrence:
    """Одно конкретное вхождение события."""
    event_id: int
    title: str
    notes: str = ""
    date: str = ""  # YYYY-MM-DD (локальная дата пользователя)
    start: str = ""  # HH:MM
    duration: int = 60
    kind: str = "single"  # single|recurring
    lab: str | None = None
    photo: str | None = None
    key: str = field(default="")

    def __post_init__(self):
        if not self.key:
            self.key = f"{self.event_id}:{self.date}"


def iso_weekday(d: date) -> int:
    """1=пн ... 7=вс."""
    return d.isoweekday() if d.isoweekday() else 7


def ymd(d: date) -> str:
    return d.strftime("%Y-%m-%d")


def parse_ymd(s: str) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date()


def combine_local(d: date, hhmm: str, tz: ZoneInfo) -> datetime:
    h, m = map(int, hhmm.split(":"))
    return datetime(d.year, d.month, d.day, h, m, tzinfo=tz)


def to_min(hhmm: str) -> int:
    h, m = map(int, hhmm.split(":"))
    return h * 60 + m


def from_min(mins: int) -> str:
    mins = mins % 1440
    return f"{mins // 60:02d}:{mins % 60:02d}"


def days_between(a: date, b: date) -> int:
    return (b - a).days


def parse_weekdays(s: str | None) -> list[int]:
    if not s:
        return []
    return [int(x) for x in s.split(",") if x]


def _matches_rule(ev, d: date) -> bool:
    """Проверяет, попадает ли дата d в правило события ev."""
    start = parse_ymd(ev.start_date)
    if d < start:
        return False
    if ev.until_date and d > parse_ymd(ev.until_date):
        return False
    iv = max(1, ev.interval or 1)

    if ev.freq == "DAILY":
        return days_between(start, d) % iv == 0

    if ev.freq == "WEEKLY":
        wds = parse_weekdays(ev.by_weekday)
        if iso_weekday(d) not in wds:
            return False
        # номер недели относительно недели начала
        start_monday = start - timedelta(days=iso_weekday(start) - 1)
        d_monday = d - timedelta(days=iso_weekday(d) - 1)
        w = (d_monday - start_monday).days // 7
        return w % iv == 0

    if ev.freq == "MONTHLY":
        months = (d.year - start.year) * 12 + (d.month - start.month)
        if months % iv != 0:
            return False
        # «схлопывание»: 31-е число в коротком месяце -> последний день месяца
        import calendar

        last_day = calendar.monthrange(d.year, d.month)[1]
        target = min(start.day, last_day)
        return d.day == target

    if ev.freq == "YEARLY":
        years = d.year - start.year
        if years % iv != 0:
            return False
        if d.month != start.month:
            return False
        import calendar

        last_day = calendar.monthrange(d.year, d.month)[1]
        target = min(start.day, last_day)
        return d.day == target

    return False


def expand(
    ev,
    date_from: date,
    date_to: date,
    tz: ZoneInfo,
    exceptions: list | None = None,
) -> list[Occurrence]:
    """Разворачивает событие в вхождения внутри [date_from, date_to] (включительно)."""
    exc = exceptions or []
    out: list[Occurrence] = []

    if ev.kind == "single":
        if ev.starts_at is None:
            return out
        d_local = ev.starts_at.astimezone(tz).date()
        if date_from <= d_local <= date_to:
            out.append(
                Occurrence(
                    event_id=ev.id,
                    title=ev.title,
                    notes=ev.notes or "",
                    date=ymd(d_local),
                    start=ev.starts_at.astimezone(tz).strftime("%H:%M"),
                    duration=ev.duration_minutes,
                    kind="single",
                    lab=ev.lab,
                    photo=ev.photo,
                )
            )
        return out

    if not ev.start_date or not ev.time_local:
        return out

    start = parse_ymd(ev.start_date)
    end = parse_ymd(ev.until_date) if ev.until_date else date_to

    # защита от бесконечного цикла: перебираем не больше, чем дней в окне (+1)
    guard_bound = (min(end, date_to) - max(date_from, start)).days + 2

    d = max(date_from, start)
    guard = 0
    while d <= min(end, date_to) and guard < guard_bound:
        guard += 1
        if not _matches_rule(ev, d):
            d += timedelta(days=1)
            continue
        ds = ymd(d)
        matched = [e for e in exc if e.occurrence_date == ds]
        if matched and matched[0].action == "cancel":
            d += timedelta(days=1)
            continue
        if matched and matched[0].action == "move" and matched[0].new_starts_at:
            moved = matched[0].new_starts_at.astimezone(tz)
            out.append(
                Occurrence(
                    event_id=ev.id,
                    title=ev.title,
                    notes=ev.notes or "",
                    date=ymd(moved.date()),
                    start=moved.strftime("%H:%M"),
                    duration=ev.duration_minutes,
                    kind="recurring",
                    lab=ev.lab,
                    photo=ev.photo,
                )
            )
        else:
            out.append(
                Occurrence(
                    event_id=ev.id,
                    title=ev.title,
                    notes=ev.notes or "",
                    date=ds,
                    start=ev.time_local,
                    duration=ev.duration_minutes,
                    kind="recurring",
                    lab=ev.lab,
                    photo=ev.photo,
                )
            )
        d += timedelta(days=1)

    out.sort(key=lambda o: (o.date, o.start))
    return out


def describe_rule(ev, tz_label: str = "") -> str:
    """Человеческое описание правила (для бота и карточек)."""
    if ev.freq == "DAILY":
        s = "каждый день" if ev.interval == 1 else f"каждые {ev.interval} дня"
    elif ev.freq == "WEEKLY":
        wds = ", ".join(WD_ACC.get(w, str(w)) for w in parse_weekdays(ev.by_weekday))
        s = f"каждую {wds}" if ev.interval == 1 else f"каждые {ev.interval} недели ({wds})"
    elif ev.freq == "MONTHLY":
        s = "каждый месяц" if ev.interval == 1 else f"каждые {ev.interval} месяца"
    elif ev.freq == "YEARLY":
        s = "каждый год" if ev.interval == 1 else f"каждые {ev.interval} года"
    else:
        s = "повтор"
    if ev.until_date:
        u = parse_ymd(ev.until_date)
        s += f" до {u.day} {MONTHS_GEN[u.month - 1]}"
    if tz_label:
        s += f" ({tz_label})"
    return s


def duration_label(mins: int) -> str:
    if not mins:
        return ""
    if mins < 60:
        return f"{mins} мин"
    h = mins // 60
    m = mins % 60
    return f"{h} ч {m} мин" if m else f"{h} ч"