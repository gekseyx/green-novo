"""Серверные операции записи факта полива."""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.plants.models import Plant

from .models import WateringLog, WateringSchedule


@transaction.atomic
def mark_watered(plant: Plant, user) -> WateringLog:
    """Отметить полив; доступ к растению проверяется вызывающим API.

    Блокировка растения объединяет операции для существующего расписания,
    первого полива и записей из ранее архивированных расписаний.
    """
    plant = Plant.objects.select_for_update().select_related("species").get(pk=plant.pk)
    if plant.archived_at is not None:
        raise ValidationError({"detail": "Нельзя полить архивированное растение."})

    now = timezone.now()
    last_log = (
        WateringLog.objects.filter(schedule__plant_id=plant.pk, archived_at__isnull=True)
        .order_by("-watered_at", "-pk")
        .first()
    )
    if last_log is not None and now - last_log.watered_at < timedelta(hours=24):
        raise ValidationError({
            "detail": "Это растение полили недавно.",
            "last_watered_at": last_log.watered_at.isoformat(),
        })

    schedule = WateringSchedule.objects.filter(
        plant_id=plant.pk, archived_at__isnull=True
    ).first()
    first_watering = schedule is None
    if first_watering:
        # Вид и его норма принадлежат справочнику паспортизации; значения
        # отсутствующей нормы нельзя заменять вымышленными значениями.
        species = plant.species
        if species is None or not species.watering_interval_days:
            raise ValidationError({"detail": "Для растения не указана норма полива."})
        schedule = WateringSchedule.objects.create(
            plant=plant,
            owner=user,
            norm_source=species,
            interval_days=species.watering_interval_days,
            preferred_watering_time=species.watering_time,
            water_amount_ml=species.watering_norm_ml,
        )

    today = timezone.localdate(now)
    scheduled_date = schedule.next_watering_date
    log_status = (
        WateringLog.Status.OVERDUE
        if scheduled_date is not None and scheduled_date < today
        else WateringLog.Status.NORMAL
    )
    log = WateringLog.objects.create(
        schedule=schedule,
        watered_by=user,
        watered_at=now,
        scheduled_next_date=scheduled_date if not first_watering else None,
        planned_water_amount_ml=schedule.water_amount_ml,
        interval_days_at_watering=schedule.interval_days,
        status=log_status,
    )

    # Дата следующего полива и проекция в паспорте обновляются в той же
    # транзакции, что и журнал; при ошибке все изменения откатываются.
    schedule.last_watered_at = now
    schedule.next_watering_date = today + timedelta(days=schedule.interval_days)
    schedule.save(update_fields=["last_watered_at", "next_watering_date", "updated_at"])
    plant.last_watering_at = now
    plant.save(update_fields=["last_watering_at", "updated_at"])
    return log
