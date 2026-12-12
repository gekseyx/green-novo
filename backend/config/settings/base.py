"""
Базовые настройки платформы Green Novo.

Файл принадлежит владельцу платформы: изменения — только через PR.
Настройки окружения читаются из .env в корне репозитория (см. .env.example).
"""
from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(
    DEBUG=(bool, False),
    DJANGO_SECRET_KEY=(str, "dev-insecure-change-me"),
    DJANGO_ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    CORS_ALLOWED_ORIGINS=(list, ["http://localhost:5173"]),
    SERVICE_TOKEN=(str, ""),
)
# .env лежит в корне монорепозитория; отсутствие файла — не ошибка.
environ.Env.read_env(BASE_DIR.parent / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Сторонние
    "rest_framework",
    "corsheaders",
    "drf_spectacular",
    # Модули платформы (по одному на команду)
    "apps.accounts",  # владелец платформы: авторизация и пользователи
    "apps.plants",  # команда 1: паспортизация растений
    "apps.watering",  # команда 2: полив
    "apps.diary",  # команда 3: дневник наблюдений
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# База данных проекта — SQLite (технологический стек платформы).
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ВАЖНО: задаётся до первой миграции. Модель User прописывает владелец платформы
# (см. backend/apps/accounts/models.py).
AUTH_USER_MODEL = "accounts.User"

# Вход по username ИЛИ email (кастомный бэкенд accounts); стандартный —
# оставлен для прав суперпользователя и admin-форм.
AUTHENTICATION_BACKENDS = [
    "apps.accounts.backends.EmailOrUsernameBackend",
    "django.contrib.auth.backends.ModelBackend",
]

REST_FRAMEWORK = {
    # Просроченный/повреждённый JWT не должен превращать публичный AllowAny-ресурс
    # в 401; на закрытых эндпоинтах IsAuthenticated по-прежнему вернёт 401.
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "core.authentication.LenientJWTAuthentication",
    ],
    # По умолчанию всё закрыто; эндпоинты без авторизации открываются
    # осознанно в конкретном view (allow_any).
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "core.pagination.DefaultPagination",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "core.exception_handler.normalized_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "UPDATE_LAST_LOGIN": True,
}

# Сервисный токен для доверенных сервисов (бот Max): заголовок X-Service-Token.
SERVICE_TOKEN = env("SERVICE_TOKEN")

CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS")

SPECTACULAR_SETTINGS = {
    "TITLE": "Green Novo API",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

LANGUAGE_CODE = "ru"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"

# --- НАСТРОЙКИ МЕДИА-ФАЙЛОВ (ЗАГРУЗКА ФОТО) ---
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# Логирование: всё в stdout/stderr (journald на проде, см. docs/07-deploy.md).
# Без этого блока при DEBUG=False дефолтная конфигурация Django режет логи
# django.request фильтром require_debug_true — трейсбеки 500 не пишутся никуда.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "console": {
            "format": "[{asctime}] {levelname} {name}: {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "console",
        },
    },
    # Корневой логгер принимает все записи (в т.ч. django.request, django.security),
    # поэтому трейсбеки 500 видны и в продакшене, и при разработке.
    "root": {"handlers": ["console"], "level": "INFO"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
