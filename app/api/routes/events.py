"""API-роуты событий (ТЗ §7.2): просмотр вхождений, CRUD, исключения одного вхождения."""
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import current_user
from app.core import events as events_service
from app.core.recurrence import Occurrence
from app.core.schemas import (
    EventOut,
    EventRecurringIn,
    EventSingleIn,
    OccurrenceCancel,
    OccurrenceMove,
    OccurrenceOut,
)
from app.db.models import Event, User
from app.db.session import get_session

router = APIRouter(prefix="/events", tags=["events"])


def _event_out(ev: Event) -> EventOut:
    by_weekday = None
    if ev.by_weekday:
        by_weekday = [int(x) for x in ev.by_weekday.split(",") if x.strip()]
    return EventOut(
        id=ev.id,
        title=ev.title,
        notes=ev.notes,
        kind=ev.kind,
        starts_at=ev.starts_at,
        ends_at=ev.ends_at,
        freq=ev.freq,
        interval=ev.interval,
        by_weekday=by_weekday,
        time_local=ev.time_local,
        start_date=ev.start_date,
        until_date=ev.until_date,
        duration_minutes=ev.duration_minutes,
        lab=ev.lab,
        photo=ev.photo,
        deleted_at=ev.deleted_at,
    )


@router.get("", response_model=list[OccurrenceOut])
async def list_occurrences(
    from_: str = Query(alias="from"),
    to: str = Query(),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    """Все вхождения (единичные + серии с исключениями) в диапазоне дат."""
    try:
        df, dt = date.fromisoformat(from_), date.fromisoformat(to)
    except ValueError:
        raise HTTPException(status_code=422, detail="Даты в формате YYYY-MM-DD")
    if (dt - df).days > 366:
        raise HTTPException(status_code=422, detail="Окно не больше 366 дней")
    tz = ZoneInfo(user.timezone or "Asia/Krasnoyarsk")
    occ = await events_service.expand_user(session, user.id, df, dt, tz)
    return [OccurrenceOut(**o.__dict__) for o in occ]


@router.get("/{event_id}", response_model=EventOut)
async def get_event(event_id: int, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    ev = await events_service.get_event(session, event_id, user.id)
    if not ev:
        raise HTTPException(status_code=404, detail="Событие не найдено")
    return _event_out(ev)


@router.post("", response_model=EventOut, status_code=201)
async def create_event(
    body: EventSingleIn | EventRecurringIn,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    if isinstance(body, EventRecurringIn):
        payload = {
            "title": body.title,
            "notes": body.notes,
            "kind": "recurring",
            "freq": body.freq,
            "interval": body.interval,
            "by_weekday": ",".join(map(str, body.by_weekday or [])),
            "time_local": body.time_local,
            "start_date": body.start_date,
            "until_date": body.until_date,
            "duration_minutes": body.duration_minutes,
            "lab": body.lab,
        }
        try:
            date.fromisoformat(body.start_date)
        except ValueError:
            raise HTTPException(status_code=422, detail="start_date в формате YYYY-MM-DD")
    else:
        payload = {
            "title": body.title,
            "notes": body.notes,
            "kind": "single",
            "starts_at": body.starts_at,
            "ends_at": body.ends_at,
            "duration_minutes": body.duration_minutes,
            "lab": body.lab,
        }
    ev = await events_service.create_event(session, user.id, payload)
    return _event_out(ev)


@router.patch("/{event_id}", response_model=EventOut)
async def update_event(
    event_id: int,
    body: EventSingleIn | EventRecurringIn,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    ev = await events_service.get_event(session, event_id, user.id)
    if not ev:
        raise HTTPException(status_code=404, detail="Событие не найдено")
    if isinstance(body, EventRecurringIn) and ev.kind == "recurring":
        payload = {
            "title": body.title, "notes": body.notes,
            "freq": body.freq, "interval": body.interval,
            "by_weekday": ",".join(map(str, body.by_weekday or [])),
            "time_local": body.time_local, "start_date": body.start_date,
            "until_date": body.until_date, "duration_minutes": body.duration_minutes,
            "lab": body.lab,
        }
    elif isinstance(body, EventSingleIn) and ev.kind == "single":
        payload = {
            "title": body.title, "notes": body.notes,
            "starts_at": body.starts_at, "ends_at": body.ends_at,
            "duration_minutes": body.duration_minutes, "lab": body.lab,
        }
    else:
        raise HTTPException(status_code=400, detail="Kind события нельзя менять — создайте новое")
    ev = await events_service.update_event(session, ev, payload)
    return _event_out(ev)


@router.delete("/{event_id}", status_code=204)
async def delete_event(event_id: int, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    ev = await events_service.get_event(session, event_id, user.id)
    if not ev:
        raise HTTPException(status_code=404, detail="Событие не найдено")
    await events_service.delete_event(session, ev)


@router.delete("/{event_id}/occurrences/{occurrence_date}", status_code=204)
async def cancel_occurrence(
    event_id: int,
    occurrence_date: str,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    ev = await events_service.get_event(session, event_id, user.id)
    if not ev:
        raise HTTPException(status_code=404, detail="Событие не найдено")
    await events_service.cancel_occurrence(session, ev, occurrence_date)


@router.patch("/{event_id}/occurrences/{occurrence_date}", status_code=204)
async def move_occurrence(
    event_id: int,
    occurrence_date: str,
    body: OccurrenceMove,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    ev = await events_service.get_event(session, event_id, user.id)
    if not ev:
        raise HTTPException(status_code=404, detail="Событие не найдено")
    await events_service.move_occurrence(session, ev, occurrence_date, body.new_starts_at)