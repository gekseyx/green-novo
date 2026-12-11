import logging

from django.core.management.base import BaseCommand

from apps.watering.models import WateringSchedule
from apps.watering.weather import WeatherError, forecast
from apps.watering.weather_adjustments import apply_heat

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
        for schedule in schedules.iterator():
            try:
                days = forecast(schedule.plant.latitude, schedule.plant.longitude,
                                timezone_name=options["timezone"])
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
                logger.exception("Не удалось получить погоду для расписания %s", schedule.pk)
        self.stdout.write(f"Обновлено расписаний: {updated}; ошибок прогноза: {failures}.")
