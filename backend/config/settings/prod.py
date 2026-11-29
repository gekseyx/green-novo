"""Настройки продакшена/стенда (gunicorn + config.wsgi)."""
from .base import *  # noqa: F403

DEBUG = False

# Секрет обязателен в продакшене.
SECRET_KEY = env("DJANGO_SECRET_KEY")  # noqa: F405 — упадёт, если не задан

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
