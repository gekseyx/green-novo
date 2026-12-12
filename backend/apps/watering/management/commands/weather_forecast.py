import json
from dataclasses import asdict

from django.core.management.base import BaseCommand, CommandError

from apps.plants.models import Plant
from apps.watering.weather import WeatherError, forecast


class Command(BaseCommand):
    help = "Показать прогноз на три дня для растения, не меняя расписание."

    def add_arguments(self, parser):
        parser.add_argument("plant_id", type=int)
        parser.add_argument("--timezone", default="Europe/Moscow")

    def handle(self, *args, **options):
        try:
            plant = Plant.objects.get(pk=options["plant_id"], archived_at__isnull=True)
        except Plant.DoesNotExist as exc:
            raise CommandError("Действующее растение не найдено.") from exc
        try:
            days = forecast(plant.latitude, plant.longitude, timezone_name=options["timezone"])
        except WeatherError as exc:
            raise CommandError(str(exc)) from exc
        output = json.dumps([asdict(day) for day in days], default=str, ensure_ascii=False)
        self.stdout.write(output)
