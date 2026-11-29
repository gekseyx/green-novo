from rest_framework.routers import DefaultRouter

from .views import WateringScheduleViewSet

# Префикс /api/v1/watering/ задан в config/urls.py — здесь регистрируем без него.
router = DefaultRouter()
router.register("schedules", WateringScheduleViewSet, basename="watering-schedules")

urlpatterns = router.urls
