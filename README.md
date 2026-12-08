# Календарь с Telegram-ботом (маршрут B: Render + Supabase)

Личный календарь для 5–10 человек: сайт (неделя/день) + Telegram-бот с уведомлениями.
Стек: **FastAPI + aiogram 3 + SQLAlchemy 2 + PostgreSQL** (локально — SQLite).
Деплой: **Render** (вебхук-бот, сердцебиение) + **Supabase** (Postgres + Storage) — бесплатно, без своего ПК, из РФ.

---

## Быстрый старт локально (5 минут)

```bash
# 1. Скопировать переменные и заполнить BOT_TOKEN (от @BotFather)
cp .env.example .env

# 2. Установка
python -m venv .venv
.venv\Scripts\activate            # Windows
source .venv/bin/activate         # Linux/macOS
pip install -e ".[dev]"

# 3. Создать таблицы и запустить (локально бот в режиме polling)
alembic upgrade head
uvicorn app.main:app --reload
```

Сайт: http://localhost:8000 · Бот отвечает в Telegram (BOT_MODE=polling работает сразу).

---

## Как включить всё бесплатно (пошагово, «оживление»)

Ниже — точный порядок. Итог: бот и сайт работают с бесплатного хостинга, вы не платите ничего.

### Шаг 0. Узнать свой токен бота (5 минут)
1. Откройте Telegram → найдите **@BotFather** (галочка — официальный).
2. Нажмите **Start** → команда `/newbot`.
3. Введите имя бота (например, «Планер K») → затем username, **обязательно оканчивающийся на `bot`** (например `@PlanerK_bot`).
4. BotFather пришлёт токен вида `123456:ABC-DEF...`. Скопируйте его (сейчас он виден впервые навсегда).

### Шаг 1. Создать репозиторий на GitHub (10 минут)
1. Зайдите на **github.com** → войдите (или зарегистрируйтесь).
2. Кнопка **New repository** → имя `calendar-bot` → **Create repository** (пустой, без README).
3. На странице репозитория нажмите **Uploading an existing file** и загрузите **все файлы этой папки** (включая `.env.example`, но не создавая `.env` — его в GitHub не кладём).
4. Загрузите → **Commit changes**.

### Шаг 2. Создать пустую базу и хранилище в Supabase (10 минут)
1. Зайдите на **supabase.com** → **Start your project** (можно через GitHub).
2. Создайте организацию и проект. Укажите страну ближайшую (например, Frankfurt).
3. После создания откройте **Project Settings → Database → Connection string**:
   - Скопируйте **URI** (для `postgresql://...`). Это ваш `DATABASE_URL`.
4. Откройте **Storage → New bucket** → имя `photos` → **Public bucket** → Create.
5. **Project Settings → API** → скопируйте **Project URL** (это `SUPABASE_URL`) и **service_role** ключ (это `SUPABASE_SERVICE_KEY`; обращайтесь с ним как с паролем).

### Шаг 3. Деплой на Render (15 минут)
1. Зайдите на **render.com** → **New + → Web Service**.
2. Подключите GitHub-аккаунт и выберите репозиторий `calendar-bot`.
3. Настройки:
   - **Framework:** `Python`
   - **Build Command:** `pip install -r requirements.txt`  *(если нет файла — укажите `pip install -e . && alembic upgrade head`)*
   - **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
4. **Instance Type:** `Free`
5. Раскройте **Advanced** → **Environment** — добавьте переменные (см. таблицу ниже), затем **Create Web Service**.
6. Render соберёт приложение и даст адрес **`https://<имя>.onrender.com`**. Запомните его.

Нужные переменные в панели Render:

| Переменная | Значение |
|---|---|
| `APP_ENV` | `prod` |
| `BOT_TOKEN` | токен из BotFather |
| `BOT_USERNAME` | например `PlanerK_bot` |
| `BOT_MODE` | `webhook` |
| `WEBHOOK_BASE_URL` | `https://<имя>.onrender.com` |
| `WEBHOOK_SECRET` | любая случайная строка (например `s3cr3t-webhook`) |
| `HEARTBEAT_SECRET` | другая случайная строка |
| `SESSION_SECRET` | длинная случайная строка |
| `DATABASE_URL` | строка `postgresql://...` из Supabase |
| `SUPABASE_URL` | Project URL из Supabase |
| `SUPABASE_SERVICE_KEY` | service_role из Supabase |

### Шаг 4. Сердцебиение — чтобы бесплатное приложение не спало (5 минут)
1. Зайдите на **uptimerobot.com** → войдите через Google/GitHub.
2. **Add New Monitor** → **HTTP(s)**:
   - URL: `https://<имя>.onrender.com/health?secret=<HEARTBEAT_SECRET>`
   - **Monitoring Interval: 5 minutes**
   - Create.
3. Готово: каждые 5 минут UptimeRobot будит Render и триггерит проверку уведомлений.

### Шаг 5. Проверка (5 минут)
1. Откройте `https://<имя>.onrender.com/register` — создайте аккаунт через ссылку на бота.
2. В Telegram напишите боту `/start` → привязать аккаунт → бот пришлёт логин/пароль.
3. Зайдите на сайт по логину → создайте событие → бот «Сегодня» покажет его.
4. Нажмите `+10 мин` (демо-часы) или дождитесь — придёт уведомление.

---

## Роли файлов

```
app/
  main.py            — FastAPI: сайт + API + webhook-бот (BOT_MODE определяет polling/webhook)
  config.py          — настройки из окружения
  db/                — SQLAlchemy-модели (users, events, exceptions, sessions, notifications)
  core/              — recurrence (повторения), events (CRUD), parser (даты из текста),
                       auth (argon2 + сессии), notifier (уведомления), photos, schemas
  bot/               — aiogram: меню, добавление дел, настройки, фото
  api/routes/        — /api/auth, /api/events, /telegram/webhook, /health
  web/               — HTML-сайт (login, register, app)
migrations/          — alembic
deploy/              — (при необходимости) docker-compose для собственного сервера
tests/               — тесты (recurrence и др.)
```

## Лицензии и безопасность

- Пароли — argon2id. Сессии — серверные, sha256 в БД, HttpOnly cookie.
- `.env` и ключи не коммитим. В проде `SESSION_SECRET`, `WEBHOOK_SECRET`, `HEARTBEAT_SECRET` — случайные и разные.
- Ограничения бесплатных планов: Render спит ~15 мин без запросов (лечится сердцебиением), Supabase паузится после ~7 дней без активности, 500 МБ Postgres и ~1 ГБ Storage.