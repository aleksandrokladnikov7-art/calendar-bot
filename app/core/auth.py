"""Безопасность: пароли (argon2), серверные сессии, одноразовые токены привязки ТГ (ТЗ §10, §3)."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import LinkToken, Session as DBSession, User

_ph = PasswordHasher()

SESSION_TTL_DAYS = 30


def hash_password(pw: str) -> str:
    return _ph.hash(pw)


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return _ph.verify(hashed, pw)
    except VerifyMismatchError:
        return False


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def create_session(session: AsyncSession, user_id: int, user_agent: str = "", ip: str = "") -> str:
    token = new_session_token()
    db = DBSession(
        user_id=user_id,
        token_hash=hash_token(token),
        user_agent=user_agent[:255],
        ip=ip,
        expires_at=datetime.now(timezone.utc) + timedelta(days=SESSION_TTL_DAYS),
    )
    session.add(db)
    await session.commit()
    return token


async def get_user_by_session(session: AsyncSession, token: str | None) -> User | None:
    if not token:
        return None
    h = hash_token(token)
    res = await session.execute(
        select(DBSession).where(DBSession.token_hash == h, DBSession.expires_at > datetime.now(timezone.utc))
    )
    db = res.scalar_one_or_none()
    if not db:
        return None
    usr = await session.get(User, db.user_id)
    if not usr or usr.status != "active":
        return None
    db.last_used_at = datetime.now(timezone.utc)
    await session.commit()
    return usr


async def logout_session(session: AsyncSession, token: str | None) -> None:
    if not token:
        return
    res = await session.execute(select(DBSession).where(DBSession.token_hash == hash_token(token)))
    db = res.scalar_one_or_none()
    if db:
        await session.delete(db)
        await session.commit()


async def create_link_token(session: AsyncSession, user_id: int, purpose: str = "register") -> LinkToken:
    token = secrets.token_urlsafe(32)
    lt = LinkToken(
        token=token,
        user_id=user_id,
        purpose=purpose,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
    )
    session.add(lt)
    await session.commit()
    await session.refresh(lt)
    return lt


async def consume_link_token(session: AsyncSession, token: str, purpose: str | None = None):
    """Возвращает (пользователь, токен) и помечает как использованный, либо None."""
    res = await session.execute(select(LinkToken).where(LinkToken.token == token))
    lt = res.scalar_one_or_none()
    if not lt or lt.used_at is not None:
        return None
    if lt.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        return None
    if purpose and lt.purpose != purpose:
        return None
    usr = await session.get(User, lt.user_id)
    if not usr:
        return None
    lt.used_at = datetime.now(timezone.utc)
    await session.commit()
    return usr, lt