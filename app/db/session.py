"""Подключение к БД (SQLAlchemy async) и фабрика сессий."""
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings


class Base(DeclarativeBase):
    pass


def _engine():
    settings = get_settings()
    kw = {"echo": False}
    if settings.database_url.startswith("postgresql"):
        kw["pool_size"] = 5
        kw["max_overflow"] = 10
    return create_async_engine(settings.database_url, **kw)


engine = _engine()
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_session():
    """FastAPI-зависимость: выдаёт сессию БД на время запроса."""
    async with SessionLocal() as session:
        yield session