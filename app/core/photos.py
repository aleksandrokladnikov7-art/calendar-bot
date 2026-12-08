"""Хранение фото: Supabase Storage (S3-совместимый) или локальная папка для разработки.

В проде (Render, эфемерный диск) файлы НЕ кладём на диск — только в Supabase.
В dev, если SUPABASE_URL не задан, используем uploads/ и отдаём статикой.
"""
import asyncio
import mimetypes
import uuid
from pathlib import Path

import httpx

from app.config import get_settings


async def _upload_supabase(data: bytes, ext: str, content_type: str) -> str:
    s = get_settings()
    key = f"photos/{uuid.uuid4().hex}.{ext}"
    url = f"{s.supabase_url}/storage/v1/object/{s.supabase_bucket}/{key}"
    headers = {
        "Authorization": f"Bearer {s.supabase_service_key}",
        "Content-Type": content_type,
        "x-upsert": "false",
    }
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post(url, headers=headers, content=data)
        if r.status_code >= 400:
            raise RuntimeError(f"Supabase upload failed: {r.status_code} {r.text[:200]}")
    return f"{s.supabase_url}/storage/v1/object/public/{s.supabase_bucket}/{key}"


async def _upload_local(data: bytes, ext: str) -> str:
    s = get_settings()
    Path(s.upload_dir).mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.{ext}"
    (Path(s.upload_dir) / name).write_bytes(data)
    return f"/uploads/{name}"


async def save_photo(data: bytes, filename: str = "photo") -> str:
    """Сохраняет байты фото, возвращает публичный URL."""
    ctype = mimetypes.guess_type(filename)[0] or "image/jpeg"
    ext = (filename.rsplit(".", 1)[-1] if "." in filename else "jpg").lower()
    if ext not in {"jpg", "jpeg", "png", "webp", "gif"}:
        ext = "jpg"
    s = get_settings()
    if s.supabase_url and s.supabase_service_key:
        return await _upload_supabase(data, ext, ctype)
    return await _upload_local(data, ext)


async def download_telegram_file(token: str, file_path: str) -> bytes:
    url = f"https://api.telegram.org/file/bot{token}/{file_path}"
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.get(url)
        r.raise_for_status()
        return r.content


# dev-хелпер: убедиться, что папка uploads существует при старте
def ensure_upload_dir() -> None:
    s = get_settings()
    Path(s.upload_dir).mkdir(parents=True, exist_ok=True)