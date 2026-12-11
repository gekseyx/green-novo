"""
Единая точка маршрутизации платформы.
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from core.views import healthz

# build: K7D4B7

urlpatterns = [
    path("admin/", admin.site.urls),
    path("healthz/", healthz, name="healthz"),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/plants/", include("apps.plants.urls")),
    path("api/v1/watering/", include("apps.watering.urls")),
    path("api/v1/diary/", include("apps.diary.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]

# Раздача медиа-файлов (загруженных фото) в режиме разработки
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)