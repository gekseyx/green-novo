import logging

from django.core.management.base import BaseCommand

from apps.watering.models import WateringSchedule
from apps.watering.weather import WeatherError, forecast
from apps.watering.weather_adjustments import apply_heat
from apps.watering.weather_store import DEFAULT_LOCATION, cached_forecast, save_forecast

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Скорректировать ближайший полив по прогнозу жары."

    def add_arguments(self, parser):
        parser.add_argument("--timezone", default="Europe/Moscow")

    def handle(self, *args, **options):
        updated = failures = 0
        schedules = WateringSchedule.objects.filter(
            archived_at__isnull=True, plant__archived_at__isnull=True,
            plant__school__archived_at__isnull=True,
            plant__use_weather_forecast=True, next_watering_date__isnull=False,
        ).select_related("plant")
        schedules = list(schedules)
        locations = {(s.plant.latitude, s.plant.longitude) for s in schedules}
        locations.add(DEFAULT_LOCATION)
        forecasts = {}
        for latitude, longitude in locations:
            try:
                days = forecast(latitude, longitude, timezone_name=options["timezone"])
                save_forecast(latitude, longitude, options["timezone"], days)
            except WeatherError:
                failures += 1
                logger.exception(
                    "Не удалось обновить прогноз для координат %s, %s",
                    latitude,
                    longitude,
                )
                days = cached_forecast(latitude, longitude, options["timezone"])
            forecasts[(latitude, longitude)] = days
        for schedule in schedules:
            days = forecasts[(schedule.plant.latitude, schedule.plant.longitude)]
            try:
                day = next(
                    (item for item in days if item.date == schedule.next_watering_date), None
                )
                if day and apply_heat(
                    schedule.pk, day.date, day.temperature_mean, timezone_name=options["timezone"],
                    expected_schedule_updated_at=schedule.updated_at,
                    expected_location=(schedule.plant.latitude, schedule.plant.longitude),
                ):
                    updated += 1
            except WeatherError:
                failures += 1
                logger.exception("Не удалось обработать погоду для расписания %s", schedule.pk)
        self.stdout.write(f"Обновлено расписаний: {updated}; ошибок прогноза: {failures}.")
