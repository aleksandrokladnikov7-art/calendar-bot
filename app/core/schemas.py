"""Pydantic-схемы для API (ТЗ §7)."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class LinkTokenRequest(BaseModel):
    username: str | None = Field(default=None, max_length=64)


class LinkTokenResponse(BaseModel):
    token: str
    deep_link: str
    expires_at: datetime


class LoginRequest(BaseModel):
    login: str
    password: str


class ResetRequest(BaseModel):
    login: str


class ResetConfirm(BaseModel):
    token: str
    new_password: str = Field(min_length=8)


class ChangePassword(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)


class UserOut(BaseModel):
    id: int
    login: str
    timezone: str
    notify_enabled: bool
    notify_offset_minutes: int
    telegram_username: str | None = None
    telegram_linked: bool = False

    model_config = {"from_attributes": True}


class UserPatch(BaseModel):
    timezone: str | None = None
    notify_enabled: bool | None = None
    notify_offset_minutes: int | None = Field(default=None, ge=0, le=240)


class EventSingleIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    notes: str | None = None
    kind: Literal["single"] = "single"
    starts_at: datetime
    ends_at: datetime | None = None
    duration_minutes: int = Field(default=60, ge=1)
    lab: str | None = None


class EventRecurringIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    notes: str | None = None
    kind: Literal["recurring"] = "recurring"
    freq: Literal["DAILY", "WEEKLY", "MONTHLY", "YEARLY"]
    interval: int = Field(default=1, ge=1, le=30)
    by_weekday: list[int] | None = None  # 1=пн..7=вс
    time_local: str
    start_date: str
    until_date: str | None = None
    duration_minutes: int = Field(default=60, ge=1)
    lab: str | None = None


EventIn = EventSingleIn | EventRecurringIn


class EventOut(BaseModel):
    id: int
    title: str
    notes: str | None = None
    kind: str
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    freq: str | None = None
    interval: int = 1
    by_weekday: list[int] | None = None
    time_local: str | None = None
    start_date: str | None = None
    until_date: str | None = None
    duration_minutes: int
    lab: str | None = None
    photo: str | None = None
    deleted_at: datetime | None = None

    model_config = {"from_attributes": True}


class OccurrenceOut(BaseModel):
    key: str
    event_id: int
    title: str
    notes: str = ""
    date: str
    start: str
    duration: int
    kind: str
    lab: str | None = None
    photo: str | None = None


class OccurrenceCancel(BaseModel):
    action: Literal["cancel"] = "cancel"


class OccurrenceMove(BaseModel):
    action: Literal["move"] = "move"
    new_starts_at: datetime