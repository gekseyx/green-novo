"""Настройки продакшена/стенда (gunicorn + config.wsgi)."""
from .base import *  # noqa: F403

DEBUG = False

# Секрет обязателен в продакшене.
SECRET_KEY = env("DJANGO_SECRET_KEY")  # noqa: F405 — упадёт, если не задан

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Каталог collectstatic (админка Django); раздаёт nginx, см. docs/07-deploy.md.
STATIC_ROOT = BASE_DIR / "staticfiles"  # noqa: F405 — BASE_DIR из star-import
