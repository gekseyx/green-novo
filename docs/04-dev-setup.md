# 04. Настройка окружения

Docker не используется — каждый сервис поднимается локально.

## Предварительно (все)

- Python 3.13+, Node 22+, Git.
- Склонировать репозиторий: `git clone <repo>` (клонируется весь монорепозиторий — так задумано).
- `cp .env.example .env` в корне — значения по умолчанию подходят для локальной разработки.

## Команды backend-модулей (паспортизация, полив, дневник)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements/dev.txt
python manage.py migrate                 # SQLite, создаётся автоматически
python manage.py seed_plants_reference   # обязательно: без справочника статусов создание растений падает с 400
python manage.py create_demo_data        # школа, класс, учитель T0001, ученик S0001
python manage.py sync_weather            # необязательно: прогноз для виджета погоды и корректировки полива
python manage.py runserver               # http://localhost:8000
```

Проверить себя: `python manage.py test apps.<модуль>` и `ruff check .`.

## Команда фронтенда / любой команде нужен UI

```bash
cd frontend
npm install
npm run dev      # http://localhost:5173, /api проксируется на localhost:8000
```

Backend при этом должен быть поднят (в отдельном терминале). Логин: ученик `S0001` / `demo1234`, учитель `T0001` или `teacher@demo.local` / `demo1234`, админ `A0001` / `demo1234` (вход в `/admin/`). `T0002` / `demo1234` — заявка учителя «на согласовании»: до утверждения (раздел «Учителя») его вход закрыт.

## Команда бота (Max)

```bash
cd services/assistant-bot
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8080   # http://localhost:8080
```

- Токен бота: `BOT_MAX_TOKEN` в `.env` (как получить — `services/assistant-bot/README.md`).
- Backend должен быть поднят: `BACKEND_URL` по умолчанию `http://localhost:8000`.
- Проверка: `curl http://localhost:8080/healthz`.

## Полезное

| Задача | Команда |
|---|---|
| Стиль backend | `ruff check . && ruff format --check .` в `backend/` |
| Тесты backend | `python manage.py test` |
| Сборка frontend | `npm run build` в `frontend/` |
| Swagger UI | http://localhost:8000/api/docs/ (прод: https://green.ano-cst.ru/api/docs/) |
| OpenAPI-схема | http://localhost:8000/api/schema/ (прод: https://green.ano-cst.ru/api/schema/) |
| Бэкап БД | скопировать файл `backend/db.sqlite3` |
| Сброс данных разработки | удалить `backend/db.sqlite3`, затем `migrate` + `seed_plants_reference` + `create_demo_data` |

## Типичные проблемы

- **Frontend 401 на всех запросах** — не выполнен вход или backend не поднят; проверьте `curl http://localhost:8000/healthz`.
- **Изменили модель, миграция не создаётся** — вы не в `backend/`, или app не в `INSTALLED_APPS`.
- **`npm ci` падает** — нет `package-lock.json`: сначала один раз выполните `npm install` и закоммитьте lock-файл.
- **Порт занят** — backend: `python manage.py runserver 8001` (+ поправить прокси в `frontend/vite.config.ts`), frontend: `npm run dev -- --port 5174`.
