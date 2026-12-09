from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from core.models import BaseModel


class WateringSchedule(BaseModel):
    """Регулярный полив растения; у растения может быть одно активное расписание."""

    # Старые записи каркаса не содержат растение: не назначаем его наугад.
    # Новые записи обязаны указывать растение через API.
    plant = models.ForeignKey(
        "plants.Plant", on_delete=models.PROTECT, related_name="watering_schedules",
        null=True, blank=True, verbose_name="Растение",
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="watering_schedules",
        null=True, blank=True, verbose_name="Создатель",
    )
    norm_source = models.ForeignKey(
        "plants.Species", on_delete=models.PROTECT, related_name="watering_schedules",
        null=True, blank=True, verbose_name="Источник нормы",
    )
    interval_days = models.PositiveIntegerField(
        default=3, validators=[MinValueValidator(1)], verbose_name="Интервал, дней"
    )
    preferred_watering_time = models.TimeField(null=True, blank=True, verbose_name="Время полива")
    last_watered_at = models.DateTimeField(null=True, blank=True, verbose_name="Последний полив")
    next_watering_date = models.DateField(null=True, blank=True, verbose_name="Следующий полив")
    notes = models.TextField(blank=True, verbose_name="Заметки")

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Расписание полива"
        verbose_name_plural = "Расписания полива"
        constraints = [
            models.UniqueConstraint(
                fields=["plant"], condition=Q(archived_at__isnull=True, plant__isnull=False),
                name="watering_one_active_schedule_per_plant",
            ),
            models.CheckConstraint(
                condition=Q(plant__isnull=True) | Q(interval_days__gte=1),
                name="watering_positive_interval",
            ),
        ]

    def __str__(self):
        return f"Каждые {self.interval_days} дн."


class WateringLog(BaseModel):
    """Факт полива; дата плана сохраняется такой, какой была до полива."""

    class Status(models.TextChoices):
        NORMAL = "normal", "По графику"
        OVERDUE = "overdue", "С опозданием"

    schedule = models.ForeignKey(
        WateringSchedule, on_delete=models.PROTECT, related_name="logs", verbose_name="Расписание"
    )
    watered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="watering_logs",
        verbose_name="Кто полил",
    )
    watered_at = models.DateTimeField(verbose_name="Дата полива")
    scheduled_next_date = models.DateField(null=True, blank=True, verbose_name="Плановая дата")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NORMAL)

    class Meta:
        ordering = ["-watered_at", "-id"]
        verbose_name = "Полив"
        verbose_name_plural = "Журнал поливов"
