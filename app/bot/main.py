"""Инициализация бота: Dispatcher, роутеры, режим polling/webhook.

В webhook-режиме (прод) апдейты приходят на /telegram/webhook и передаются
в dp.feed_update(). Сердцебиение /health тоже будит приложение.
"""
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from app.config import get_settings
from app.bot.handlers import (
    events_handler,
    menu_handler,
    photo_handler,
    settings_handler,
)
from app.bot.middlewares import DbSessionMiddleware

logger = logging.getLogger(__name__)

bot: Bot | None = None
dp: Dispatcher | None = None


def get_bot() -> Bot:
    global bot
    if bot is None:
        s = get_settings()
        bot = Bot(token=s.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    return bot


def get_dp() -> Dispatcher:
    global dp
    if dp is None:
        dp = Dispatcher(storage=MemoryStorage())
        dp.update.middleware(DbSessionMiddleware())
        dp.include_router(menu_handler.router)
        dp.include_router(events_handler.router)
        dp.include_router(settings_handler.router)
        dp.include_router(photo_handler.router)
    return dp


async def setup_webhook() -> None:
    s = get_settings()
    b = get_bot()
    url = f"{s.webhook_base_url.rstrip('/')}{s.webhook_path}"
    await b.set_webhook(url=url, secret_token=s.webhook_secret or None,
                        allowed_updates=["message", "callback_query"])
    logger.info("Webhook set: %s", url)


async def delete_webhook() -> None:
    b = get_bot()
    await b.delete_webhook()


async def start_polling() -> None:
    d = get_dp()
    b = get_bot()
    await b.delete_webhook()
    logger.info("Polling started")
    await d.start_polling(b)


async def feed_update(payload: dict, secret: str | None = None) -> None:
    """Обработка входящего апдейта из webhook-роута."""
    s = get_settings()
    if s.webhook_secret and secret != s.webhook_secret:
        raise PermissionError("bad webhook secret")
    d = get_dp()
    b = get_bot()
    await d.feed_update(b, payload)