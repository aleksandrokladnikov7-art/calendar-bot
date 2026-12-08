"""Настройки приложения: всё из переменных окружения (или .env)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Calendar Bot"
    app_env: str = "local"  # local | prod
    debug: bool = False

    # --- Telegram ---
    bot_token: str = ""
    bot_username: str = ""
    # 'polling' — локально/дома; 'webhook' — на Render (маршрут B)
    bot_mode: str = "polling"
    webhook_base_url: str = ""
    webhook_secret: str = ""

    # --- База данных ---
    # dev: sqlite+aiosqlite:///./calendar.db  |  prod: postgresql+asyncpg://...
    database_url: str = "sqlite+aiosqlite:///./calendar.db"

    # --- Supabase (фото) ---
    supabase_url: str = ""
    supabase_service_key: str = ""
    supabase_bucket: str = "photos"

    # --- Безопасность ---
    # секрет для подписи/шифрования сессий; в проде обязательно менять
    session_secret: str = "change-me-in-production"

    # --- Сердцебиение / уведомления ---
    heartbeat_secret: str = "heartbeat"
    notify_offset_default: int = 10
    default_timezone: str = "Asia/Krasnoyarsk"

    upload_dir: str = "./uploads"

    @property
    def is_webhook(self) -> bool:
        return self.bot_mode == "webhook"

    @property
    def webhook_path(self) -> str:
        return "/telegram/webhook"


@lru_cache
def get_settings() -> Settings:
    return Settings()