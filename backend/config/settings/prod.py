"""Настройки продакшена/стенда (gunicorn + config.wsgi)."""
from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403

DEBUG = False

# Секрет обязателен в продакшене: base.py задаёт development-default,
# поэтому здесь проверяем не только отсутствие переменной, но и само dev-значение.
SECRET_KEY = env("DJANGO_SECRET_KEY")  # noqa: F405
if not SECRET_KEY or SECRET_KEY == "dev-insecure-change-me":
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY обязателен в продакшене и не должен использовать dev-значение."
    )

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Каталог collectstatic (админка Django); раздаёт nginx, см. docs/07-deploy.md.
STATIC_ROOT = BASE_DIR / "staticfiles"  # noqa: F405 — BASE_DIR из star-import
