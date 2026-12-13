from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    WateringLogViewSet,
    WateringScheduleViewSet,
    assign_schedule,
    cancel_watering,
    stored_weather,
    water_plant,
)

# Префикс /api/v1/watering/ задан в config/urls.py — здесь регистрируем без него.
router = DefaultRouter()
router.register("schedules", WateringScheduleViewSet, basename="watering-schedules")
router.register("logs", WateringLogViewSet, basename="watering-logs")

urlpatterns = [
    path("weather/", stored_weather, name="watering-weather"),
    path("plants/<int:plant_id>/water/", water_plant, name="watering-plant-water"),
    path("plants/<int:plant_id>/cancel-watering/", cancel_watering, name="watering-plant-cancel"),
    path("plants/<int:plant_id>/assign-schedule/", assign_schedule, name="watering-plant-assign"),
] + router.urls
