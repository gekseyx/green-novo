"""Хранение прогнозов и ограничение возраста данных для расчётов."""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import WeatherForecastDay
from .weather import WeatherDay

MAX_AGE = timedelta(days=2)
DEFAULT_LOCATION = (44.7239, 37.7689)
DEFAULT_TIMEZONE = "Europe/Moscow"


def save_forecast(latitude, longitude, timezone_name, days):
    fetched_at = timezone.now()
    with transaction.atomic():
        for day in days:
            WeatherForecastDay.objects.update_or_create(
                latitude=latitude, longitude=longitude, timezone_name=timezone_name,
                date=day.date,
                defaults={"code": day.code, "temperature_min": day.temperature_min,
                          "temperature_max": day.temperature_max,
                          "temperature_mean": day.temperature_mean,
                          "precipitation_mm": day.precipitation_mm, "fetched_at": fetched_at},
            )


def cached_forecast(latitude, longitude, timezone_name):
    rows = WeatherForecastDay.objects.filter(
        latitude=latitude, longitude=longitude, timezone_name=timezone_name,
        fetched_at__gte=timezone.now() - MAX_AGE,
    ).order_by("date")
    return [WeatherDay(row.date, row.code, row.temperature_min, row.temperature_max,
                       row.temperature_mean, row.precipitation_mm) for row in rows]
