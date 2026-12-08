"""API-роуты аутентификации (ТЗ §7.1): регистрация с сайта через токен, вход, сессии, сброс."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.auth import (
    create_link_token,
    create_session,
    get_user_by_session,
    hash_password,
    logout_session,
    verify_password,
)
from app.core.schemas import (
    ChangePassword,
    LinkTokenRequest,
    LinkTokenResponse,
    LoginRequest,
    ResetConfirm,
    ResetRequest,
    UserOut,
    UserPatch,
)
from app.db.models import User
from app.db.session import get_session

router = APIRouter(prefix="/auth", tags=["auth"])
SESSION_COOKIE = "cal_session"


def _cookie(token: str, days: int = 30) -> dict:
    s = get_settings()
    return {
        "key": SESSION_COOKIE,
        "value": token,
        "httponly": True,
        "secure": s.app_env != "local",
        "samesite": "lax",
        "max_age": days * 86400,
        "path": "/",
    }


async def current_user(request: Request, session: AsyncSession = Depends(get_session)) -> User:
    user = await get_user_by_session(session, request.cookies.get(SESSION_COOKIE))
    if not user:
        raise HTTPException(status_code=401, detail="Не авторизован")
    return user


@router.post("/link-token", response_model=LinkTokenResponse)
async def make_link_token(body: LinkTokenRequest, session: AsyncSession = Depends(get_session)):
    """Шаг 1 регистрации с сайта: создаём пользователя (pending) и токен для бота.

    Пароль НЕ генерится здесь: его создаст бот при привязке и покажет в Telegram
    (ТЗ §3.1). Пока поле содержит заглушку — войти нельзя до привязки.
    """
    s = get_settings()
    if not s.bot_username:
        raise HTTPException(status_code=500, detail="BOT_USERNAME не задан")
    login = f"u_{secrets_hex()}"
    user = User(
        login=login,
        password_hash=hash_password(secrets_password()),  # временная заглушка
        telegram_username=(body.username or "").strip() or None,
        status="pending",
    )
    session.add(user)
    await session.flush()
    lt = await create_link_token(session, user.id, purpose="register")
    deep = f"https://t.me/{s.bot_username}?start={lt.token}"
    return LinkTokenResponse(token=lt.token, deep_link=deep, expires_at=lt.expires_at)


@router.get("/link-status")
async def link_status(token: str, session: AsyncSession = Depends(get_session)):
    from app.db.models import LinkToken

    res = await session.execute(select(LinkToken).where(LinkToken.token == token))
    lt = res.scalar_one_or_none()
    if not lt:
        return {"status": "expired"}
    if lt.used_at is not None:
        return {"status": "active"}
    if lt.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        return {"status": "expired"}
    return {"status": "pending"}


@router.post("/login")
async def login(body: LoginRequest, response: Response, request: Request, session: AsyncSession = Depends(get_session)):
    res = await session.execute(select(User).where(User.login == body.login.strip()))
    user = res.scalar_one_or_none()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")
    if user.status == "blocked":
        raise HTTPException(status_code=403, detail="Аккаунт заблокирован")
    token = await create_session(
        session, user.id, user_agent=request.headers.get("user-agent", ""),
        ip=request.client.host if request.client else "",
    )
    response.set_cookie(**_cookie(token))
    return {"ok": True}


@router.post("/logout")
async def logout(request: Request, response: Response, session: AsyncSession = Depends(get_session)):
    await logout_session(session, request.cookies.get(SESSION_COOKIE))
    response.delete_cookie(SESSION_COOKIE)
    return {"ok": True}


@router.post("/reset/request")
async def reset_request(body: ResetRequest, session: AsyncSession = Depends(get_session)):
    """Всегда 202, чтобы не раскрывать существование логина."""
    res = await session.execute(select(User).where(User.login == body.login.strip()))
    user = res.scalar_one_or_none()
    if user:
        await create_link_token(session, user.id, purpose="reset")
    return {"ok": True}


@router.post("/reset/confirm")
async def reset_confirm(body: ResetConfirm, session: AsyncSession = Depends(get_session)):
    from app.core.auth import consume_link_token

    res = await consume_link_token(session, body.token, purpose="reset")
    if not res:
        raise HTTPException(status_code=400, detail="Токен недействителен")
    user, _ = res
    user.password_hash = hash_password(body.new_password)
    await session.commit()
    return {"ok": True}


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(current_user)):
    return UserOut(
        id=user.id,
        login=user.login,
        timezone=user.timezone,
        notify_enabled=user.notify_enabled,
        notify_offset_minutes=user.notify_offset_minutes,
        telegram_username=user.telegram_username,
        telegram_linked=user.telegram_id is not None,
    )


@router.patch("/me", response_model=UserOut)
async def patch_me(body: UserPatch, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(user, k, v)
    await session.commit()
    return UserOut(
        id=user.id,
        login=user.login,
        timezone=user.timezone,
        notify_enabled=user.notify_enabled,
        notify_offset_minutes=user.notify_offset_minutes,
        telegram_username=user.telegram_username,
        telegram_linked=user.telegram_id is not None,
    )


@router.post("/me/password")
async def change_password(
    body: ChangePassword,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Текущий пароль неверен")
    user.password_hash = hash_password(body.new_password)
    await session.commit()
    return {"ok": True}


@router.post("/me/unlink-telegram")
async def unlink_telegram(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    user.telegram_id = None
    await session.commit()
    return {"ok": True}


def secrets_hex() -> str:
    import secrets

    return secrets.token_hex(3)


def secrets_password() -> str:
    import secrets
    import string

    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(10))