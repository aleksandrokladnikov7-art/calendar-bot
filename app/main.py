"""Точка входа приложения (FastAPI): сайт + API + webhook-бот.

Запуск:
  uvicorn app.main:app --host 0.0.0.0 --port 8000

Режимы (BOT_MODE):
  polling — локально/домашний сервер: бот сам ходит за апдейтами.
  webhook — проде (Render): Telegram шлёт апдейты на /telegram/webhook,
            сердцебиение /health будит приложение и гоняет уведомления.
"""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.api.routes import auth, events, telegram
from app.bot.main import delete_webhook, get_bot, setup_webhook, start_polling
from app.config import get_settings
from app.core.photos import ensure_upload_dir
from app.db.session import engine, SessionLocal
from app.db.models import Base  # noqa: F401  — регистрирует модели

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)


async def _init_db() -> None:
    """Автосоздание таблиц при старте (для упрощения деплоя).
    В проде лучше управлять через alembic; это безопасный фолбэк."""
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("Таблицы БД готовы (create_all)")
    except Exception as e:  # noqa: BLE001
        logger.warning("Не удалось create_all: %s", e)


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    await _init_db()
    ensure_upload_dir()

    polling_task = None
    if s.is_webhook:
        await setup_webhook()
    else:
        # локальный режим: бот сам ходит за апдейтами (задача в том же процессе)
        import asyncio

        async def _run_polling():
            try:
                await start_polling()
            except Exception as e:  # noqa: BLE001
                logger.exception("polling crashed: %s", e)

        polling_task = asyncio.create_task(_run_polling())
    logger.info("BOT_MODE=%s", s.bot_mode)

    yield

    if polling_task:
        polling_task.cancel()
        try:
            await polling_task
        except (asyncio.CancelledError, Exception):  # noqa: BLE001
            pass
    if s.is_webhook:
        await delete_webhook()


app = FastAPI(title="Calendar Bot", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(events.router, prefix="/api")
app.include_router(telegram.router)


templates = Jinja2Templates(directory=str(Path(__file__).parent / "web" / "templates"))


@app.get("/")
async def index():
    """Главная: редирект на /app (фронтенд календаря)."""
    return RedirectResponse(url="/app")


@app.get("/login")
async def login_page(request: Request):
    return templates.TemplateResponse(request, "login.html")


@app.get("/register")
async def register_page(request: Request):
    return templates.TemplateResponse(request, "register.html")


@app.get("/app")
async def app_page(request: Request):
    return templates.TemplateResponse(request, "app.html")


rob = Path(__file__).parent / "web" / "static"
try:
    app.mount("/static", StaticFiles(directory=rob), name="static")
except RuntimeError:  # папка может не существовать на этапе сборки
    logger.warning("Нет папки static")
up = Path(get_settings().upload_dir)
try:
    app.mount("/uploads", StaticFiles(directory=up), name="uploads")
except RuntimeError:
    logger.warning("Нет папки uploads")