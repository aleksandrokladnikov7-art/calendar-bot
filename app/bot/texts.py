"""Тексты и клавиатуры бота (карточки дней, меню, настройки)."""
from datetime import date, timedelta

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.core.recurrence import MONTHS_GEN

WD_SHORT_REV = {1: "пн", 2: "вт", 3: "ср", 4: "чт", 5: "пт", 6: "сб", 7: "вс"}


def fmt_date(d: date) -> str:
    return f"{d.day} {MONTHS_GEN[d.month - 1]}"


def menu_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="📅 Сегодня", callback_data="day:0")
    b.button(text="📅 Завтра", callback_data="day:1")
    b.button(text="🗓 Неделя", callback_data="week")
    b.button(text="➕ Добавить", callback_data="add")
    b.button(text="⚙️ Настройки", callback_data="settings")
    b.adjust(2, 2, 1)
    return b.as_markup()


def day_card_text(occ, d: date) -> str:
    if not occ:
        return f"📅 {WD_SHORT_REV.get(d.isoweekday(), '')}, {fmt_date(d)}\n\nДел нет — день свободен."
    lines = [f"📅 {WD_SHORT_REV.get(d.isoweekday(), '')}, {fmt_date(d)}", ""]
    for o in occ:
        lines.append(f"{o.start}  {o.title}" + (" 🔁" if o.kind == "recurring" else ""))
    lines.append("")
    lines.append(f"{len(occ)} {plural_ru(len(occ), 'событие', 'события', 'событий')}")
    return "\n".join(lines)


def day_kb(occ, d: date) -> InlineKeyboardMarkup:
    """Клавиатура карточки дня: кнопки отмены вхождения (для серий) + меню."""
    b = InlineKeyboardBuilder()
    for o in occ:
        if o.kind == "recurring":
            b.button(text=f"↩️ Отменить {o.start} {o.title}", callback_data=f"cancel_occ:{o.event_id}:{o.date}")
    b.button(text="➖ Скрыть кнопки", callback_data="menu")
    b.adjust(1)
    return b.as_markup()


def week_card_text(occ, start: date) -> str:
    by_day: dict[str, list] = {}
    for o in occ:
        by_day.setdefault(o.date, []).append(o)
    lines = [f"🗓 Неделя {start.day}–{(start + timedelta(days=6)).day} {MONTHS_GEN[start.month - 1]}", ""]
    for i in range(7):
        d = start + timedelta(days=i)
        ds = d.strftime("%Y-%m-%d")
        if ds not in by_day:
            continue
        items = by_day[ds]
        line = f"{WD_SHORT_REV.get(d.isoweekday(), '')} {d.day}: " + ", ".join(
            f"{o.start} {o.title}" for o in items[:2]
        )
        if len(items) > 2:
            line += f" … ещё {len(items) - 2}"
        lines.append(line)
    if len(lines) == 1:
        lines.append("На этой неделе дел нет")
    return "\n".join(lines)


def settings_text(user) -> str:
    on = user.notify_enabled
    off = user.notify_offset_minutes
    return (
        "⚙️ Настройки\n\n"
        f"🔔 Уведомления: {'включены — за ' + str(off) + ' мин' if on else 'выключены'}\n"
        f"🌐 Часовой пояс: {user.timezone}\n"
        f"👤 Логин: {user.login}\n\n"
        "Изменения видны и на сайте."
    )


def settings_kb(on: bool, off: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="🔕 Выключить уведомления" if on else "🔔 Включить уведомления", callback_data="toggle_notify")
    b.button(text=f"⏱ За сколько: {off} мин", callback_data="cycle_offset")
    b.button(text="↩️ В меню", callback_data="menu")
    b.adjust(1)
    return b.as_markup()


def back_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="↩️ В меню", callback_data="menu")
    return b.as_markup()


def plural_ru(n: int, one: str, few: str, many: str) -> str:
    n = abs(n) % 100
    n1 = n % 10
    if 10 < n < 20:
        return many
    if 1 < n1 < 5:
        return few
    if n1 == 1:
        return one
    return many