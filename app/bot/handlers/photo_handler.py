"""Приём фото в бота: к будущему черновику (FSM), к сегодняшнему событию или ищем по названию.

Поток (маршрут B):
  1. Пользователь отправил фото (message.photo / message.document).
  2. Скачиваем файл через bot.get_file + bot.download_file.
  3. Сохраняем в Supabase Storage (или локально в dev) через core.photos.save_photo.
  4. Если в FSM идёт создание дела — прикрепляем к черновику (станет photo события).
  5. Иначе ищем событие на сегодня; если есть — прикрепляем.
  6. Если нет — просим написать название события, которому прикрепить фото.
"""
from datetime import date, timedelta

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.events_handler import AddFlow
from app.core.photos import save_photo
from app.db.models import Event, User

router = Router(name="photo")


def _now_date_str() -> str:
    return date.today().isoformat()


@router.message(F.photo)
async def on_photo(message: Message, session: AsyncSession, state: FSMContext, bot) -> None:
    user: User | None = None
    res = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
    user = res.scalar_one_or_none()
    if not user:
        await message.answer("Сначала привяжите аккаунт — перейдите по ссылке с сайта.")
        return

    photo = message.photo[-1]
    file = await bot.get_file(photo.file_id)
    data = await bot.download_file(file.file_path)
    data_bytes = data.read()

    try:
        url = await save_photo(data_bytes, filename=f"tg_{photo.file_id}.jpg")
    except Exception as e:  # noqa: BLE001
        await message.answer(f"Не удалось сохранить фото: {e}")
        return

    st = await state.get_state()
    if st in {AddFlow.title.state, AddFlow.when.state}:
        data_state = await state.get_data()
        data_state["photo"] = url
        await state.set_data(data_state)
        await message.answer("📎 Фото добавлено к делу. Осталось указать «когда» — например «завтра 14:00».")
        return

    today = _now_date_str()
    res2 = await session.execute(
        select(Event).where(
            and_(
                Event.user_id == user.id,
                Event.kind == "single",
                Event.deleted_at.is_(None),
            )
        )
    )
    candidates = [e for e in res2.scalars().all() if e.starts_at and e.starts_at.date().isoformat() == today]
    if candidates:
        ev = candidates[0]
        ev.photo = url
        await session.commit()
        await message.answer(f"📎 Фото прикреплено к «{ev.title}» ({today}).")
        return

    await message.answer("📎 Фото принято. Напишите название события, к которому его прикрепить.")


@router.message(F.document)
async def on_document(message: Message, session: AsyncSession, state: FSMContext, bot) -> None:
    if not (message.document and message.document.mime_type and message.document.mime_type.startswith("image/")):
        await message.answer("Прикрепите, пожалуйста, изображение (фото или картинку).")
        return
    doc = message.document
    file = await bot.get_file(doc.file_id)
    data = await bot.download_file(file.file_path)
    data_bytes = data.read()
    try:
        url = await save_photo(data_bytes, filename=doc.file_name or f"tg_{doc.file_id}")
    except Exception as e:  # noqa: BLE001
        await message.answer(f"Не удалось сохранить фото: {e}")
        return
    await message.answer(f"📎 Фото сохранено: {doc.file_name or 'изображение'}. Сейчас прикреплю…")

    st = await state.get_state()
    if st in {AddFlow.title.state, AddFlow.when.state}:
        data_state = await state.get_data()
        data_state["photo"] = url
        await state.set_data(data_state)
        await message.answer("Фото добавлено к делу. Укажите «когда» — например «завтра 14:00».")
        return

    user: User | None = None
    res = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
    user = res.scalar_one_or_none()
    today = _now_date_str()
    res2 = await session.execute(
        select(Event).where(
            and_(Event.user_id == user.id, Event.kind == "single", Event.deleted_at.is_(None))
        )
    )
    candidates = [e for e in res2.scalars().all() if e.starts_at and e.starts_at.date().isoformat() == today]
    if candidates:
        ev = candidates[0]
        ev.photo = url
        await session.commit()
        await message.answer(f"📎 Фото прикреплено к «{ev.title}» ({today}).")
        return
    await message.answer("📎 Фото принято. Напишите название события, к которому его прикрепить.")