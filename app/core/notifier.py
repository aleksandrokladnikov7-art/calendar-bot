"""Планировщик уведомлений (ТЗ §11) в режиме webhook-приложения.

Никакого фонового цикла: вызывается из /health (сердцебиение UptimeRobot)
и из каждого webhook-апдейта. Дедупликация — через notification_log
(уникальный индекс user_id+occurrence_key): одно вхождение = одно сообщение.
"""
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.texts import fmt_date
from app.core import events as events_service
from app.core.recurrence import duration_label
from app.db.models import NotificationLog, User

logger = logging.getLogger(__name__)

# сообщения старше этого порога не отправляем (помечаем skipped)
MAX_LATE = timedelta(minutes=60)


async def tick(session: AsyncSession, sender) -> int:
    """Проверяет события, наступившие в окне [now, now], и шлёт уведомления.

    sender — async callable (user, text) -> bool (успех). Возвращает число
    отправленных/попыток для логирования.
    """
    now = datetime.now(timezone.utc)
    res = await session.execute(
        select(User).where(User.status == "active", User.notify_enabled.is_(True))
    )
    users = list(res.scalars().all())
    sent = 0

    for user in users:
        tz = ZoneInfo(user.timezone or "Asia/Krasnoyarsk")
        offset = timedelta(minutes=user.notify_offset_minutes or 0)
        # окно: сегодня и завтра (запас на полночь)
        today_local = now.astimezone(tz).date()
        occ = await events_service.expand_user(
            session, user.id, today_local, today_local + timedelta(days=1), tz
        )
        for o in occ:
            # локальный старт события
            dd = datetime.strptime(o.date, "%Y-%m-%d").replace(tzinfo=tz)
            hh, mm = map(int, o.start.split(":"))
            start_dt = dd.replace(hour=hh, minute=mm)
            start_utc = start_dt.astimezone(timezone.utc)
            fire_at = start_utc - offset

            # уже отправлено или событие уже далеко в прошлом
            if fire_at > now + timedelta(minutes=1):
                continue
            if start_utc + timedelta(minutes=1) < now - MAX_LATE:
                continue

            existing = await session.execute(
                select(NotificationLog).where(
                    NotificationLog.user_id == user.id,
                    NotificationLog.occurrence_key == o.key,
                )
            )
            if existing.scalar_one_or_none():
                continue

            # «бронируем» уведомление (INSERT .. ON CONFLICT обходит гонки)
            log = NotificationLog(
                user_id=user.id,
                event_id=o.event_id,
                occurrence_key=o.key,
                fire_at=fire_at,
                status="sending",
            )
            session.add(log)
            await session.flush()

            rem_min = int(round((start_utc - now).total_seconds() / 60))
            if rem_min <= 0:
                head = "🔔 Начинается сейчас!"
            else:
                head = f"⏰ Через {rem_min} мин"
            text = (
                f"{head}\n"
                f"<b>{o.title}</b>\n"
                f"{o.start} · {duration_label(o.duration)}\n"
                f"{fmt_date(datetime.strptime(o.date, '%Y-%m-%d').date())}"
            )
            try:
                ok = await sender(user.telegram_id, text)
            except Exception as e:  # noqa: BLE001
                ok = False
                log.error = str(e)[:500]
            log.status = "sent" if ok else "failed"
            await session.commit()
            if ok:
                sent += 1

    return sent


async def send_message_simple(bot, chat_id: int, text: str) -> bool:
    """Отправка в Telegram; 403 (бот заблокирован) возвращает False без исключения."""
    from aiogram.exceptions import TelegramForbiddenError, TelegramAPIError

    try:
        await bot.send_message(chat_id, text)
        return True
    except TelegramForbiddenError:
        return False
    except TelegramAPIError:
        return False