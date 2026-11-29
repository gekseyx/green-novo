"""
Единая точка маршрутизации платформы.

Префиксы модулей задаются ТОЛЬКО здесь. Внутри своих apps команды
регистрируют роутер с пустым префиксом (см. apps/watering/urls.py).
Добавление нового модуля — строка include() + PR к владельцу платформы.
"""
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from core.views import healthz

urlpatterns = [
    path("admin/", admin.site.urls),
    path("healthz/", healthz, name="healthz"),
    # Модули платформы
    path("api/v1/auth/", include("apps.accounts.urls")),  # владелец платформы
    # apps/plants — модель Plant и API появятся в блоке «Паспортизация» (команда 1)
    path("api/v1/watering/", include("apps.watering.urls")),  # команда 2
    path("api/v1/diary/", include("apps.diary.urls")),  # команда 3
    # Документация API
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]
