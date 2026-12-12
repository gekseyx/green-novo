# Укоренись в Новороссийске

Единая платформа для ухода за растениями: паспортизация, ИИ-консультации, планирование полива и дневник наблюдений.

## Стек

- **Бэкенд:** Python 3, Django DRF, SQLite. Бот Max — отдельный Python-сервис (FastAPI).
- **Фронтенд:** TypeScript, React, Vite SPA, TailwindCSS, Ionic Framework, TanStack Query + Zustand, Dexie (локальное хранилище), OpenStreetMap + MapLibre GL JS.
- **Без Docker**: каждый сервис запускается локально (venv / npm / uvicorn).

## Подпроекты и владельцы

| Модуль                     | Что делает                                 | Владелец           | Где живёт                                                   |
| -------------------------- | ------------------------------------------ | ------------------ | ----------------------------------------------------------- |
| Авторизация и пользователи | Единый вход, JWT, привязка бота            | Владелец платформы | `backend/apps/accounts/`, `frontend/src/features/auth/`     |
| Паспортизация растений     | Каталог растений, паспорт каждого растения | Команда 1          | `backend/apps/plants/`, `frontend/src/features/plants/`     |
| ИИ-ассистент               | Чат-бот в Max, консультации по уходу       | Команда 2          | `services/assistant-bot/`                                   |
| Полив                      | Планирование полива с учётом погоды        | Команда 3          | `backend/apps/watering/`, `frontend/src/features/watering/` |
| Дневник наблюдений         | Мониторинг роста и состояния растений      | Команда 4          | `backend/apps/diary/`, `frontend/src/features/diary/`       |

## Архитектура

- **Модульный монолит**: один Django-проект, каждая команда владеет своим Django-app.
- **Монорепозиторий**: весь код в одном репозитории, владение закреплено через `CODEOWNERS`.
- **Один React-SPA** (Ionic + Vite, mobile-first) с feature-модулями по командам.
- **Бот Max** — отдельный сервис, общается с backend через сервисный токен.

Подробнее: [docs/01-architecture.md](docs/01-architecture.md).

## Быстрый старт

Backend (SQLite):

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements/dev.txt
python manage.py migrate
python manage.py seed_plants_reference   # обязательно: справочники видов/статусов растений
python manage.py create_demo_data        # школа, класс, учитель T0001, ученик S0001
python manage.py sync_weather            # необязательно: прогноз для виджета погоды и корректировки полива
python manage.py runserver               # http://localhost:8000
```

Frontend (в отдельном терминале):

```bash
cd frontend
npm install
npm run dev                              # http://localhost:5173
```

- API: http://localhost:8000/api/v1/
- Swagger UI: http://localhost:8000/api/docs/ (прод: https://green.ano-cst.ru/api/docs/)
- OpenAPI-схема: http://localhost:8000/api/schema/ (прод: https://green.ano-cst.ru/api/schema/)
- Демо: ученик `S0001` / `demo1234`, учитель `T0001` (или `teacher@demo.local`) / `demo1234`

Настройки окружения — через `cp .env.example .env` (значения по умолчанию подходят для локальной разработки).

Подробнее под каждую команду — [docs/04-dev-setup.md](docs/04-dev-setup.md).

## Правила для команд (коротко)

1. Трогайте только свою директорию: `backend/apps/<модуль>/` и `frontend/src/features/<модуль>/`.
2. Изменения в `backend/core/`, `backend/apps/accounts/`, `backend/config/`, `frontend/src/shared/`, `frontend/src/app/` — только через PR к владельцу платформы.
3. URL-префиксы `/api/v1/<модуль>/` задаются в `backend/config/urls.py` — внутри своего app префикс не добавляйте.
4. Общие сущности (например, `Plant`) принадлежат своей команде; остальные ссылаются на них FK и не меняют их модель.
5. Важные данные архивируются (`archive()`), а не удаляются — правило в [docs/03-team-workflow.md](docs/03-team-workflow.md).

Полные правила и git-flow: [docs/03-team-workflow.md](docs/03-team-workflow.md).

## Документация

- [docs/01-architecture.md](docs/01-architecture.md) — границы модулей, схема, принятые решения
- [docs/02-api-contracts.md](docs/02-api-contracts.md) — контракты API: авторизация, модули, сервисный токен
- [docs/03-team-workflow.md](docs/03-team-workflow.md) — git-flow, владение кодом, ревью
- [docs/04-dev-setup.md](docs/04-dev-setup.md) — окружение для каждой команды
- [docs/05-data-model.md](docs/05-data-model.md) — модель данных (ER-диаграмма, роли, жизненные циклы)
- [docs/06-brandbook.md](docs/06-brandbook.md) — брендбук: палитра, статусы, иконки, графические элементы, правила стилизации фронтенда
- [docs/07-deploy.md](docs/07-deploy.md) — развертывание на целевой хост через GitHub Actions (SSH, systemd, nginx)

Документация команд (ведётся изолированно, в папке модуля):

- [docs/accounts/](docs/accounts/) — «Авторизация и пользователи» (владелец платформы): сценарии разделов «Преподаватели» и «Школы»
- [docs/plants/](docs/plants/) — «Паспортизация» (команда 1): сценарии, модель данных, макеты окон, внутренняя логика
- [docs/watering/](docs/watering/) — «Полив» (команда 3)
- [docs/diary/](docs/diary/) — «Дневник наблюдений» (команда 4)
