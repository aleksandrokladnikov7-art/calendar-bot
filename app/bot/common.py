"""Обёртки над aiogram-сущностями для удобного доступа к пользователю.

В aiogram 3 контекст (bot, event, state, data) прокидывается через kwargs
обработчика. Здесь собираем «контекст приложения»: сессию БД и объект User
(по telegram_id), создавая пользователя при первом обращении.
"""
from aiogram import F
from aiogram.filters import Command
from aiogram.types import Message

# Переиспользуем F и Command из aiogram в обработчиках
__all__ = ["F", "Command", "Message"]