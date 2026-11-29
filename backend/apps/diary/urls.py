from rest_framework.routers import DefaultRouter

from .views import DiaryEntryViewSet

# Префикс /api/v1/diary/ задан в config/urls.py — здесь регистрируем без него.
router = DefaultRouter()
router.register("entries", DiaryEntryViewSet, basename="diary-entries")

urlpatterns = router.urls
