"""CRUD-сервисы для событий (ТЗ §7.2)."""
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.recurrence import Occurrence, expand
from app.db.models import Event, EventException


async def get_event(session: AsyncSession, event_id: int, user_id: int) -> Event | None:
    res = await session.execute(select(Event).where(Event.id == event_id, Event.user_id == user_id))
    return res.scalar_one_or_none()


async def list_events(session: AsyncSession, user_id: int) -> list[Event]:
    res = await session.execute(select(Event).where(Event.user_id == user_id).order_by(Event.created_at))
    return list(res.scalars().all())


async def get_exceptions(session: AsyncSession, event_id: int) -> list[EventException]:
    res = await session.execute(
        select(EventException).where(EventException.event_id == event_id).order_by(EventException.occurrence_date)
    )
    return list(res.scalars().all())


async def expand_user(
    session: AsyncSession,
    user_id: int,
    date_from: date,
    date_to: date,
    tz: ZoneInfo,
) -> list[Occurrence]:
    """Все вхождения пользователя в диапазоне (единичные + серии с исключениями)."""
    events = await list_events(session, user_id)
    out: list[Occurrence] = []
    for ev in events:
        exc = await get_exceptions(session, ev.id) if ev.kind == "recurring" else []
        out.extend(expand(ev, date_from, date_to, tz, exc))
    out.sort(key=lambda o: (o.date, o.start))
    return out


async def create_event(session: AsyncSession, user_id: int, payload: dict) -> Event:
    ev = Event(user_id=user_id, **payload)
    session.add(ev)
    await session.commit()
    await session.refresh(ev)
    return ev


async def update_event(session: AsyncSession, event: Event, payload: dict) -> Event:
    for k, v in payload.items():
        setattr(event, k, v)
    await session.commit()
    await session.refresh(event)
    return event


async def delete_event(session: AsyncSession, event: Event) -> None:
    event.deleted_at = datetime.now(timezone.utc)
    await session.commit()


async def cancel_occurrence(session: AsyncSession, event: Event, occurrence_date: str) -> EventException:
    """Исключение cancel: одно вхождение серии отменяется."""
    exc = EventException(event_id=event.id, occurrence_date=occurrence_date, action="cancel")
    session.add(exc)
    await session.commit()
    await session.refresh(exc)
    return exc


async def move_occurrence(
    session: AsyncSession, event: Event, occurrence_date: str, new_start: datetime
) -> EventException:
    exc = EventException(
        event_id=event.id,
        occurrence_date=occurrence_date,
        action="move",
        new_starts_at=new_start,
    )
    session.add(exc)
    await session.commit()
    await session.refresh(exc)
    return exc