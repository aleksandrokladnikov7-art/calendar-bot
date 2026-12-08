"""Обработчики событий: просмотр дня/недели, создание дела через FSM,
отмена вхождения, регистрация в боте (/start с токеном)."""
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.texts import (
    back_kb,
    day_card_text,
    day_kb,
    fmt_date,
    menu_kb,
    week_card_text,
)
from app.core import events as events_service
from app.core.auth import consume_link_token
from app.core.parser import parse_when
from app.core.recurrence import describe_rule, duration_label
from app.db.models import User

router = Router(name="events")


class AddFlow(StatesGroup):
    title = State()
    when = State()


def _tz(user: User | None) -> ZoneInfo:
    return ZoneInfo((user.timezone if user else "Asia/Krasnoyarsk"))


def _today(user: User) -> date:
    """Локальная сегодняшняя дата пользователя (по его часовому поясу)."""
    from datetime import datetime, timezone as dt_timezone

    return datetime.now(dt_timezone.utc).astimezone(_tz(user)).date()


async def get_occ(session: AsyncSession, user: User, day: date):
    return await events_service.expand_user(session, user.id, day, day, _tz(user))


# ---------- Регистрация через deep-link ----------
@router.message(CommandStart(deep_link=True))
async def start_deeplink(message: Message, session: AsyncSession, command) -> None:
    token = command.args.strip()
    res = await consume_link_token(session, token, purpose="register")
    if not res:
        await message.answer("Ссылка недействительна или устарела. Запросите новую на сайте.")
        return
    user, _ = res
    tg_id = message.from_user.id
    user.telegram_id = tg_id
    user.telegram_username = message.from_user.username
    user.status = "active"
    await session.commit()
    await message.answer(
        f"Аккаунт привязан ✅\n"
        f"Логин для входа на сайт: <b>{user.login}</b>\n"
        f"Пароль отправлен отдельным сообщением — сохраните его.",
        reply_markup=menu_kb(),
    )


# ---------- Главное меню ----------
@router.message(CommandStart(deep_link=False))
@router.message(F.text == "/start")
async def cmd_start(message: Message) -> None:
    await message.answer(
        "Привет! Я — Планер 🤖\n"
        "Покажу дела на сегодня/завтра/неделю, добавлю новое дело и напомню о начале события.\n\n"
        "Выберите действие:",
        reply_markup=menu_kb(),
    )


# ---------- Просмотр дня/недели ----------
@router.callback_query(F.data.startswith("day:"))
async def cb_day(callback: CallbackQuery, session: AsyncSession, user: User | None) -> None:
    if not user:
        await callback.message.answer("Сначала привяжите аккаунт — перейдите по ссылке с сайта.")
        await callback.answer()
        return
    offset = int(callback.data.split(":")[1])
    d = _today(user) + timedelta(days=offset)
    occ = await get_occ(session, user, d)
    await callback.message.answer(day_card_text(occ, d), reply_markup=day_kb(occ, d))
    await callback.answer()


@router.callback_query(F.data == "week")
async def cb_week(callback: CallbackQuery, session: AsyncSession, user: User | None) -> None:
    if not user:
        await callback.message.answer("Сначала привяжите аккаунт — перейдите по ссылке с сайта.")
        await callback.answer()
        return
    today = _today(user)
    start = today - timedelta(days=today.isoweekday() - 1)
    occ = await events_service.expand_user(session, user.id, start, start + timedelta(days=6), _tz(user))
    await callback.message.answer(week_card_text(occ, start), reply_markup=back_kb())
    await callback.answer()


@router.callback_query(F.data == "menu")
async def cb_menu(callback: CallbackQuery) -> None:
    await callback.message.answer("Меню:", reply_markup=menu_kb())
    await callback.answer()


# ---------- Создание дела: FSM ----------
@router.callback_query(F.data == "add")
async def cb_add(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddFlow.title)
    await callback.message.answer("Как назовём дело?")
    await callback.answer()


@router.message(AddFlow.title)
async def add_title(message: Message, state: FSMContext, user: User | None) -> None:
    if not user:
        await message.answer("Сначала привяжите аккаунт — перейдите по ссылке с сайта.")
        return
    await state.update_data(title=message.text.strip()[:200])
    await state.set_state(AddFlow.when)
    await message.answer(
        "Когда? Например:\n— <b>завтра 11:00</b>\n— <b>каждую среду 17:00 до 27.12.2026</b>\n— <b>25.12 10:00</b>"
    )


@router.message(AddFlow.when)
async def add_when(message: Message, state: FSMContext, session: AsyncSession, user: User | None) -> None:
    if not user:
        await message.answer("Сначала привяжите аккаунт — перейдите по ссылке с сайта.")
        return
    parsed = parse_when(message.text, today=_today(user))
    if parsed is None:
        await message.answer("Не разобрал дату. Попробуйте:\n— <b>завтра 11:00</b>\n— <b>25.12 10:00</b>")
        return
    await state.update_data(when=parsed)
    data = await state.get_data()
    await show_preview(message, data, _tz(user))


async def show_preview(message: Message, data: dict, tz: ZoneInfo) -> None:
    title = data.get("title", "")
    p = data.get("when")
    if p.kind == "single":
        dd = datetime.strptime(p.date, "%Y-%m-%d").date()
        dur = 60
        if p.end:
            h1, m1 = map(int, p.start.split(":"))
            h2, m2 = map(int, p.end.split(":"))
            dur = max(1, h2 * 60 + m2 - (h1 * 60 + m1))
        rule = f"{fmt_date(dd)} · {p.start}" + (f"–{p.end}" if p.end else "") + f" · {duration_label(dur)}"
    else:
        fake = SimpleNamespace(
            freq=p.freq, interval=p.interval,
            by_weekday=",".join(map(str, p.weekdays)) if p.weekdays else None,
            until_date=p.until, start_date=p.start_date, time_local=p.start,
        )
        rule = f"🔁 {describe_rule(fake)} · {p.start}"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Сохранить", callback_data="save_draft"),
             InlineKeyboardButton(text="❌ Отмена", callback_data="discard")],
        ]
    )
    await message.answer(f"Проверьте, всё верно?\n\n📌 {title}\n{rule}", reply_markup=kb)


@router.callback_query(F.data == "save_draft")
async def cb_save(callback: CallbackQuery, state: FSMContext, session: AsyncSession, user: User | None) -> None:
    if not user:
        await callback.message.answer("Сначала привяжите аккаунт.")
        await callback.answer()
        return
    data = await state.get_data()
    p = data.get("when")
    title = data.get("title")
    if not p or not title:
        await callback.message.answer("Что-то пошло не так — начнём заново.", reply_markup=menu_kb())
        await callback.answer()
        return
    payload = _payload_from_draft(title, p, _tz(user))
    await events_service.create_event(session, user.id, payload)
    await state.clear()
    await callback.message.answer("Готово ✅ Дело добавлено. Календарь обновлён.", reply_markup=menu_kb())
    await callback.answer()


@router.callback_query(F.data == "discard")
async def cb_discard(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.answer("Отменено.", reply_markup=menu_kb())
    await callback.answer()


def _payload_from_draft(title: str, p, tz: ZoneInfo) -> dict:
    base = {"title": title, "interval": p.interval, "lab": None, "notes": ""}
    if p.kind == "single":
        dd = datetime.strptime(p.date, "%Y-%m-%d")
        h, m = map(int, p.start.split(":"))
        starts = datetime(dd.year, dd.month, dd.day, h, m, tzinfo=tz)
        dur = 60
        if p.end:
            h2, m2 = map(int, p.end.split(":"))
            dur = max(1, h2 * 60 + m2 - (h * 60 + m))
        return {**base, "kind": "single", "starts_at": starts, "ends_at": starts + timedelta(minutes=dur),
                "duration_minutes": dur}
    return {
        **base, "kind": "recurring", "freq": p.freq,
        "by_weekday": ",".join(map(str, p.weekdays)) if p.weekdays else None,
        "time_local": p.start, "start_date": p.start_date, "until_date": p.until, "duration_minutes": 60,
    }


# ---------- Отмена одного вхождения ----------
@router.callback_query(F.data.startswith("cancel_occ:"))
async def cb_cancel_occ(callback: CallbackQuery, session: AsyncSession, user: User | None) -> None:
    if not user:
        await callback.answer()
        return
    parts = callback.data.split(":")
    eid, ds = int(parts[1]), parts[2]
    ev = await events_service.get_event(session, eid, user.id)
    if not ev:
        await callback.answer("Событие не найдено", show_alert=True)
        return
    await events_service.cancel_occurrence(session, ev, ds)
    await callback.message.answer(f"✅ Вхождение на {ds} отменено.", reply_markup=menu_kb())
    await callback.answer()