"""Настройки бота: уведомления вкл/выкл, интервал напоминания (ТЗ §4.3, §4.4)."""
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.texts import menu_kb, settings_kb, settings_text
from app.db.models import User

router = Router(name="settings")

OFFSET_CHOICES = [0, 5, 10, 15, 30, 60]


async def _get_user(session: AsyncSession, tg_id: int) -> User | None:
    res = await session.execute(select(User).where(User.telegram_id == tg_id))
    return res.scalar_one_or_none()


@router.message(Command("settings"))
async def cmd_settings(message: Message, session: AsyncSession) -> None:
    user = await _get_user(session, message.from_user.id)
    if not user:
        await message.answer("Сначала привяжите аккаунт — напишите /start.")
        return
    await message.answer(settings_text(user), reply_markup=settings_kb(user.notify_enabled, user.notify_offset_minutes))


@router.callback_query(F.data == "settings")
async def cb_settings(callback: CallbackQuery, session: AsyncSession) -> None:
    user = await _get_user(session, callback.from_user.id)
    if not user:
        await callback.message.answer("Сначала привяжите аккаунт — напишите /start.")
        await callback.answer()
        return
    await callback.message.answer(settings_text(user), reply_markup=settings_kb(user.notify_enabled, user.notify_offset_minutes))
    await callback.answer()


@router.callback_query(F.data == "toggle_notify")
async def cb_toggle(callback: CallbackQuery, session: AsyncSession) -> None:
    user = await _get_user(session, callback.from_user.id)
    if not user:
        await callback.answer()
        return
    user.notify_enabled = not user.notify_enabled
    await session.commit()
    await callback.message.answer("Готово. Уведомления обновлены.")
    await callback.message.answer(settings_text(user), reply_markup=settings_kb(user.notify_enabled, user.notify_offset_minutes))
    await callback.answer()


@router.callback_query(F.data == "cycle_offset")
async def cb_offset(callback: CallbackQuery, session: AsyncSession) -> None:
    user = await _get_user(session, callback.from_user.id)
    if not user:
        await callback.answer()
        return
    cur = user.notify_offset_minutes
    try:
        idx = OFFSET_CHOICES.index(cur)
    except ValueError:
        idx = 2  # 10
    user.notify_offset_minutes = OFFSET_CHOICES[(idx + 1) % len(OFFSET_CHOICES)]
    await session.commit()
    await callback.message.answer(f"⏱ Буду предупреждать за {user.notify_offset_minutes} мин.")
    await callback.message.answer(settings_text(user), reply_markup=settings_kb(user.notify_enabled, user.notify_offset_minutes))
    await callback.answer()