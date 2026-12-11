"""
Единая точка маршрутизации платформы.

Префиксы модулей задаются ТОЛЬКО здесь. Внутри своих apps команды
регистрируют роутер с пустым префиксом (см. apps/watering/urls.py).
Добавление нового модуля — строка include() + PR к владельцу платформы.
"""
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from django.conf import settings
from django.conf.urls.static import static

from core.views import healthz

# build: K7D4B7

urlpatterns = [
    path("admin/", admin.site.urls),
    path("healthz/", healthz, name="healthz"),
    # Модули платформы
    path("api/v1/auth/", include("apps.accounts.urls")),  # владелец платформы
    path("api/v1/plants/", include("apps.plants.urls")),  # команда 1
    path("api/v1/watering/", include("apps.watering.urls")),  # команда 2
    path("api/v1/diary/", include("apps.diary.urls")),  # команда 3
    # Документация API
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]

# Раздача медиа-файлов (загруженных фото) в режиме разработки
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)