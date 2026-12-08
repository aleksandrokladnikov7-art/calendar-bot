"""Webhook-эндпоинт Telegram + служебные (health).

- POST /telegram/webhook  — приём апдейтов от Telegram (в режиме webhook), защищён secret_token.
- GET  /health            — сердцебиение UptimeRobot: будит приложение и гоняет уведомления.
"""
import logging

from fastapi import APIRouter, Header, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.main import feed_update
from app.config import get_settings
from app.core.notifier import send_message_simple, tick
from app.db.session import SessionLocal

logger = logging.getLogger(__name__)
router = APIRouter(tags=["telegram"])


@router.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
):
    s = get_settings()
    if s.webhook_secret and x_telegram_bot_api_secret_token != s.webhook_secret:
        raise HTTPException(status_code=403, detail="bad secret")
    payload = await request.json()
    try:
        await feed_update(payload, secret=x_telegram_bot_api_secret_token)
    except Exception as e:  # noqa: BLE001
        logger.exception("webhook update failed")
        return {"ok": False, "error": str(e)}
    return {"ok": True}


@router.get("/health")
async def health(secret: str | None = None):
    """Вызывается UptimeRobot каждые 5 минут: будит Render и запускает tick() синхронно."""
    from app.bot.main import get_bot

    s = get_settings()
    if s.heartbeat_secret and secret != s.heartbeat_secret:
        raise HTTPException(status_code=403, detail="bad secret")
    try:
        bot = get_bot()
        async with SessionLocal() as session:
            sent = await tick(session, lambda chat_id, text: send_message_simple(bot, chat_id, text))
        return {"ok": True, "sent": sent}
    except Exception as e:  # noqa: BLE001
        logger.exception("health tick failed")
        return {"ok": False, "error": str(e)}