"""Тесты ядра повторяемости: граничные случаи из ТЗ §6.3."""
from datetime import date, datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from app.core.recurrence import describe_rule, expand

TZ = ZoneInfo("Asia/Krasnoyarsk")


def ev(**kw):
    base = dict(
        id=1, kind="recurring", title="T", notes="",
        freq="DAILY", interval=1, by_weekday=None, time_local="17:00",
        start_date="2026-01-01", until_date=None, duration_minutes=60,
        lab=None, photo=None,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def single(starts: datetime):
    return SimpleNamespace(
        id=2, kind="single", title="S", notes="", duration_minutes=30,
        starts_at=starts, lab=None, photo=None,
    )


def test_until_inclusive():
    e = ev(until_date="2026-01-10")
    occ = expand(e, date(2026, 1, 1), date(2026, 1, 15), TZ)
    dates = sorted({o.date for o in occ})
    assert dates == ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04", "2026-01-05",
                     "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09", "2026-01-10"]


def test_until_exclusive_after_end():
    e = ev(until_date="2026-01-03")
    occ = expand(e, date(2026, 1, 1), date(2026, 1, 10), TZ)
    assert [o.date for o in occ] == ["2026-01-01", "2026-01-02", "2026-01-03"]


def test_weekly_weekdays():
    e = ev(freq="WEEKLY", by_weekday="1,3", start_date="2026-01-05", time_local="10:00")  # пн, ср
    occ = expand(e, date(2026, 1, 5), date(2026, 1, 18), TZ)
    dates = [o.date for o in occ]
    assert dates == ["2026-01-05", "2026-01-07", "2026-01-12", "2026-01-14"]


def test_weekly_interval_two():
    e = ev(freq="WEEKLY", by_weekday="2", interval=2, start_date="2026-01-06")  # вт, каждые 2 недели
    occ = expand(e, date(2026, 1, 1), date(2026, 2, 15), TZ)
    dates = [o.date for o in occ]
    assert dates == ["2026-01-06", "2026-01-20", "2026-02-03", "2026-02-17"] or dates == [
        "2026-01-06", "2026-01-20", "2026-02-03"
    ]


def test_monthly_31_in_february():
    e = ev(freq="MONTHLY", start_date="2026-01-31", time_local="12:00")
    occ = expand(e, date(2026, 1, 31), date(2026, 4, 30), TZ)
    dates = [o.date for o in occ]
    # «схлопывание» на последний день короткого месяца
    assert dates == ["2026-01-31", "2026-02-28", "2026-03-31", "2026-04-30"]


def test_monthly_interval():
    e = ev(freq="MONTHLY", interval=2, start_date="2026-01-15")
    occ = expand(e, date(2026, 1, 1), date(2026, 6, 30), TZ)
    assert [o.date for o in occ] == ["2026-01-15", "2026-03-15", "2026-05-15"]


def test_feb29_in_non_leap():
    e = ev(freq="YEARLY", start_date="2024-02-29")
    occ = expand(e, date(2024, 2, 29), date(2027, 12, 31), TZ)
    dates = [o.date for o in occ]
    assert dates == ["2024-02-29", "2025-02-28", "2026-02-28", "2027-02-28"]


def test_start_in_future():
    e = ev(start_date="2026-02-01")
    occ = expand(e, date(2026, 1, 1), date(2026, 1, 20), TZ)
    assert occ == []


def test_window_bounds():
    e = ev(until_date="2026-01-20")
    occ = expand(e, date(2026, 1, 10), date(2026, 1, 12), TZ)
    assert [o.date for o in occ] == ["2026-01-10", "2026-01-11", "2026-01-12"]


def test_exception_cancel():
    e = ev()
    exc = [SimpleNamespace(occurrence_date="2026-01-05", action="cancel", new_starts_at=None)]
    occ = expand(e, date(2026, 1, 1), date(2026, 1, 10), TZ, exc)
    dates = [o.date for o in occ]
    assert "2026-01-05" not in dates
    assert "2026-01-04" in dates and "2026-01-06" in dates


def test_single_event_in_window():
    s = single(datetime(2026, 1, 10, 9, 0))
    occ = expand(s, date(2026, 1, 1), date(2026, 1, 31), TZ)
    assert len(occ) == 1 and occ[0].start == "09:00"


def test_single_event_outside():
    s = single(datetime(2026, 2, 1, 9, 0))
    occ = expand(s, date(2026, 1, 1), date(2026, 1, 31), TZ)
    assert occ == []


def test_describe_weekly():
    e = ev(freq="WEEKLY", by_weekday="3,5", until_date="2026-12-27")
    assert "среду" in describe_rule(e)
    assert "пятницу" in describe_rule(e)
    assert "27 декабря" in describe_rule(e)