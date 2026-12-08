"""Главное меню бота: /menu — только inline-клавиатура (навигация через неё).

/start обрабатывается в events_handler: там же deep-link-регистрация по токену.
"""
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from app.bot.texts import menu_kb

router = Router(name="menu")


@router.message(Command("menu"))
async def cmd_menu(message: Message) -> None:
    await message.answer("Меню:", reply_markup=menu_kb())