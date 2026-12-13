"""Разовая корректировка ближайшего полива по прогнозу жары."""

from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db import transaction
from django.utils import timezone

from apps.plants.models import Plant

from .models import WateringSchedule, WateringScheduleAdjustment
from .weather import heat_interval


def apply_heat(
    schedule_id, target_date, temperature_mean, *, timezone_name="Europe/Moscow",
    expected_schedule_updated_at=None, expected_location=None,
):
    """Сдвинуть дату один раз, если расписание не изменилось после получения прогноза."""
    with transaction.atomic():
        plant_id = WateringSchedule.objects.filter(pk=schedule_id).values_list(
            "plant_id", flat=True
        ).first()
        if plant_id is None:
            return False
        plant = Plant.objects.select_for_update().filter(
            pk=plant_id, school__archived_at__isnull=True
        ).first()
        schedule = WateringSchedule.objects.select_for_update().filter(pk=schedule_id).first()
        now = timezone.now()
        today = timezone.localdate(now, ZoneInfo(timezone_name))
        if (not plant or plant.archived_at or not plant.use_weather_forecast or not schedule
                or schedule.archived_at or schedule.plant_id != plant.pk
                or schedule.next_watering_date != target_date or target_date <= today):
            return False
        if (expected_schedule_updated_at is not None
                and schedule.updated_at != expected_schedule_updated_at):
            return False
        if expected_location is not None and (plant.latitude, plant.longitude) != expected_location:
            return False
        if WateringScheduleAdjustment.objects.filter(
            schedule=schedule, reason=WateringScheduleAdjustment.Reason.HEAT_WAVE,
            reverted_at__isnull=True,
            applied_at__gte=schedule.last_watered_at or schedule.created_at,
        ).exists():
            return False
        interval = heat_interval(schedule.interval_days, temperature_mean)
        shifted = max(today, target_date - timedelta(days=schedule.interval_days - interval))
        if interval == schedule.interval_days or shifted >= target_date:
            return False
        adjustment, created = WateringScheduleAdjustment.objects.get_or_create(
            schedule=schedule, target_date=target_date,
            reason=WateringScheduleAdjustment.Reason.HEAT_WAVE,
            reverted_at=None,
            defaults={"resulting_date": shifted, "adjustment_days": (shifted-target_date).days,
                      "applied_at": now},
        )
        if not created:
            return False
        schedule.next_watering_date = adjustment.resulting_date
        schedule.save(update_fields=["next_watering_date", "updated_at"])
        return True
