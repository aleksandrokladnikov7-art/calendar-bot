"""SQLAlchemy-модели. Схема соответствует ТЗ (§5): users, link_tokens,
events, event_exceptions, notification_log, sessions."""
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int | None] = mapped_column(Integer, unique=True, nullable=True)
    telegram_username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    login: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Krasnoyarsk", nullable=False)
    notify_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_offset_minutes: Mapped[int] = mapped_column(SmallInteger, default=10, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)  # pending|active|blocked
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    events: Mapped[list["Event"]] = relationship(back_populates="user")


class LinkToken(Base):
    """Одноразовые токены привязки Telegram и сброса пароля."""
    __tablename__ = "link_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    token: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    purpose: Mapped[str] = mapped_column(String(16), default="register", nullable=False)  # register|reset
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    kind: Mapped[str] = mapped_column(String(12), nullable=False)  # single|recurring

    # single
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # recurring
    freq: Mapped[str | None] = mapped_column(String(10), nullable=True)  # DAILY|WEEKLY|MONTHLY|YEARLY
    interval: Mapped[int] = mapped_column(SmallInteger, default=1, nullable=False)
    by_weekday: Mapped[str | None] = mapped_column(String(40), nullable=True)  # "1,3,5" (1=пн..7=вс)
    time_local: Mapped[str | None] = mapped_column(String(5), nullable=True)  # "17:00"
    start_date: Mapped[str | None] = mapped_column(String(10), nullable=True)  # YYYY-MM-DD
    until_date: Mapped[str | None] = mapped_column(String(10), nullable=True)  # включительно
    duration_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)

    lab: Mapped[str | None] = mapped_column(String(32), nullable=True)  # id метки ("Работа", "Спорт"...)
    photo: Mapped[str | None] = mapped_column(Text, nullable=True)  # file_id (Telegram) или URL

    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped[User] = relationship(back_populates="events")
    exceptions: Mapped[list["EventException"]] = relationship(
        back_populates="event", cascade="all, delete-orphan"
    )


class EventException(Base):
    """Исключение одного вхождения серии: cancel / move."""
    __tablename__ = "event_exceptions"
    __table_args__ = (UniqueConstraint("event_id", "occurrence_date", name="uq_exception"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), nullable=False)
    occurrence_date: Mapped[str] = mapped_column(String(10), nullable=False)  # локальная дата
    action: Mapped[str] = mapped_column(String(10), nullable=False)  # cancel|move
    new_starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    new_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    event: Mapped[Event] = relationship(back_populates="exceptions")


class NotificationLog(Base):
    """Лог отправленных уведомлений. Уникальность (user_id, occurrence_key) —
    гарантия «одно вхождение = одно уведомление»."""
    __tablename__ = "notification_log"
    __table_args__ = (UniqueConstraint("user_id", "occurrence_key", name="uq_notification"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), nullable=False)
    occurrence_key: Mapped[str] = mapped_column(String(48), nullable=False)  # "{event_id}:{date}"
    fire_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="pending")  # sending|sent|failed|skipped
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Session(Base):
    """Серверные сессии: в БД хранится только sha256 токена."""
    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)