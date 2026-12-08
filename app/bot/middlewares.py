"""Middleware: сессия БД и текущий пользователь в контексте каждого апдейта.

В aiogram 3 значения, добавленные в data миддлварь, попадают в обработчики
по имени параметра (handler(**data)). Здесь кладём data["session"] и data["user"].
"""
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware, types
from sqlalchemy import select

from app.db.session import SessionLocal
from app.db.models import User


class DbSessionMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[types.TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: types.TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        async with SessionLocal() as session:
            data["session"] = session
            # пробуем определить пользователя по telegram_id (для message/callback)
            tg_id = None
            if isinstance(event, types.Message):
                tg_id = event.from_user.id if event.from_user else None
            elif isinstance(event, types.CallbackQuery):
                tg_id = event.from_user.id if event.from_user else None
            user = None
            if tg_id is not None:
                res = await session.execute(select(User).where(User.telegram_id == tg_id))
                user = res.scalar_one_or_none()
            data["user"] = user
            return await handler(event, data)