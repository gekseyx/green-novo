# 07. Развертывание на целевой хост (GitHub Actions)

Автоматизация — [`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml). Docker не используется (принцип платформы): backend — gunicorn под systemd, frontend — статика в nginx, деплой по SSH с целевого runner'а GitHub.

Триггер: пуш в `main` (кроме `docs/**` и `*.md`) и ручной запуск (`workflow_dispatch`). Одновременные деплои сериализуются (`concurrency`).

## Что делает workflow

| Job | Действия |
|---|---|
| `backend` | на хосте: `git pull --ff-only` → pip из `backend/requirements/prod.txt` → `migrate` → `collectstatic` → `systemctl restart` → smoke-проверка `/healthz/` (10 попыток по 2 с) |
| `frontend` | сборка Vite на runner'е → артефакт `frontend-dist` |
| `deploy-frontend` | rsync артефакта в каталог раздачи nginx (`--delete`) |
| `bot` | только при `DEPLOY_BOT=true`: обновление кода, pip, рестарт юнита бота |

Ошибки переменных/недоступность `/healthz/` валидят деплой. SSH-ключ не логируется (`set -x` в удалённом скрипте запрещён).

## Переменные и секреты репозитория

Variables (Settings → Variables → Actions; необязательные имеют значения по умолчанию):

| Переменная | По умолчанию | Смысл |
|---|---|---|
| `DEPLOY_HOST` | — (обязательна) | адрес целевого хоста |
| `DEPLOY_USER` | — (обязательна) | SSH-пользователь деплоя |
| `DEPLOY_PORT` | `22` | SSH-порт |
| `DEPLOY_DIR` | `/srv/green-novo` | каталог монорепозитория на хосте |
| `FRONTEND_DIR` | `/var/www/green-novo` | каталог раздачи статики SPA |
| `SERVICE_NAME` | `green-novo` | systemd-юнит backend'а |
| `SERVICE_PORT` | `8000` | порт gunicorn на хосте |
| `DEPLOY_BOT` | выключено | `true` — деплоить и бота |
| `BOT_SERVICE_NAME` | `green-novo-bot` | systemd-юнит бота |

Secrets (Settings → Secrets → Actions):

| Секрет | Смысл |
|---|---|
| `DEPLOY_SSH_KEY` | приватный SSH-ключ деплоя (`ssh-keygen -t ed25519`), публичная половина — в `~deploy/.ssh/authorized_keys` на хосте |

## Разовая настройка хоста (root или sudo)

1. Пользователь деплоя и код:

```bash
useradd -m -s /bin/bash deploy
mkdir -p /srv/green-novo && chown deploy:deploy /srv/green-novo
sudo -u deploy git clone https://github.com/sodi-center/green-novo.git /srv/green-novo
```

2. `.env` в корне монорепозитория (шаблон `.env.example`; прод-значения: `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0`, `DJANGO_ALLOWED_HOSTS=<домен>`, `CORS_ALLOWED_ORIGINS=https://<домен>`, `SERVICE_TOKEN`). Файл читается Django и systemd-юнитом.

3. Сервис backend — `/etc/systemd/system/green-novo.service`:

```ini
[Unit]
Description=Green Novo API (gunicorn)
After=network.target

[Service]
User=deploy
WorkingDirectory=/srv/green-novo/backend
EnvironmentFile=/srv/green-novo/.env
Environment=DJANGO_SETTINGS_MODULE=config.settings.prod
ExecStart=/srv/green-novo/backend/.venv/bin/gunicorn --workers 2 --bind 127.0.0.1:8000 config.wsgi
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

Рестарт из workflow разрешается точечным sudoers-файлом `/etc/sudoers.d/green-novo-deploy` (`deploy ALL=(root) NOPASSWD: /usr/bin/systemctl restart green-novo green-novo-bot`), затем `visudo -c` и `systemctl enable --now green-novo`.

4. Аналогично бот (`services/assistant-bot`, uvicorn на порту 8080, `EnvironmentFile` с `BOT_MAX_TOKEN`, `BACKEND_URL`) — юнит `green-novo-bot.service`; включается деплой переменной `DEPLOY_BOT=true`.

5. nginx (`/etc/nginx/sites-available/green-novo`, symlink в `sites-enabled`):

```nginx
server {
    listen 80;
    server_name <домен>;
    client_max_body_size 10m;

    location /api/     { proxy_pass http://127.0.0.1:8000; proxy_set_header Host $host; proxy_set_header X-Forwarded-Proto $scheme; }
    location /admin/   { proxy_pass http://127.0.0.1:8000; proxy_set_header Host $host; proxy_set_header X-Forwarded-Proto $scheme; }
    location /static/  { alias /srv/green-novo/backend/staticfiles/; }   # статика админки (collectstatic)
    location /media/   { alias /srv/green-novo/backend/media/; expires 30d; }      # загруженные фото (MEDIA_ROOT)
    location /         { root /var/www/green-novo; try_files $uri /index.html; }  # SPA-роутинг
}
```

HTTPS — `certbot --nginx -d <домен>`; `SECURE_PROXY_SSL_HEADER` в `config.settings.prod` уже рассчитан на прокси.

## Первый деплой

После настройки хоста достаточно пуша в `main` (или запустить workflow вручную): venv создаётся workflow-ом, миграции и сборка применяются автоматически. БД SQLite живёт в `backend/db.sqlite3` — бэкап копированием (см. [04-dev-setup.md](04-dev-setup.md)).

Живая документация API на стенде: Swagger UI — `https://<домен>/api/docs/`, OpenAPI-схема — `https://<домен>/api/schema/` (действующий стенд: https://green.ano-cst.ru/api/docs/). Отдельная настройка nginx не нужна: оба маршрута покрыты общим `location /api/`.

## Типичные проблемы

- **`Permission denied (publickey)`** — секрет `DEPLOY_SSH_KEY` не соответствует `authorized_keys` пользователя.
- **`sudo: a password is required`** — нет sudoers-правила из п. 3.
- **healthz не отвечает** — `systemctl status green-novo` на хосте; обычно невалидный `.env` (нет `DJANGO_SECRET_KEY`) или не создан venv.
- **Host key verification failed** — первый `ssh-keyscan` не прошёл: проверьте `DEPLOY_HOST`/`DEPLOY_PORT`.
