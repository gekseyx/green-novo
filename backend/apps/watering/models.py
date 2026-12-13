from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from core.models import BaseModel


class WeatherForecastDay(models.Model):
    """Последний полученный прогноз для координат и календарного дня."""

    latitude = models.FloatField()
    longitude = models.FloatField()
    timezone_name = models.CharField(max_length=64)
    date = models.DateField()
    code = models.IntegerField()
    temperature_min = models.FloatField()
    temperature_max = models.FloatField()
    temperature_mean = models.FloatField()
    precipitation_mm = models.FloatField()
    fetched_at = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["latitude", "longitude", "timezone_name", "date"],
            name="watering_unique_forecast_day",
        )]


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
    water_amount_ml = models.PositiveIntegerField(
        null=True, blank=True, verbose_name="Объём воды, мл"
    )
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
    """Исторический факт полива и снимок действовавших параметров расписания."""

    class Status(models.TextChoices):
        NORMAL = "normal", "По графику"
        OVERDUE = "overdue", "С опозданием"

    schedule = models.ForeignKey(
        WateringSchedule, on_delete=models.PROTECT, related_name="logs", null=True, blank=True,
        verbose_name="Расписание",
    )
    # Старые записи могут ссылаться на расписание без растения; новые всегда имеют plant.
    plant = models.ForeignKey(
        "plants.Plant", on_delete=models.PROTECT, related_name="watering_logs",
        null=True, blank=True, verbose_name="Растение",
    )
    watered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="watering_logs",
        verbose_name="Кто полил",
    )
    watered_at = models.DateTimeField(verbose_name="Дата полива")
    scheduled_next_date = models.DateField(null=True, blank=True, verbose_name="Плановая дата")
    planned_water_amount_ml = models.PositiveIntegerField(
        null=True, blank=True, verbose_name="Плановая норма воды, мл"
    )
    interval_days_at_watering = models.PositiveIntegerField(
        null=True, blank=True, verbose_name="Интервал на момент полива, дней"
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NORMAL)
    cancelled_at = models.DateTimeField(null=True, blank=True, verbose_name="Отменено")
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="cancelled_watering_logs", verbose_name="Кто отменил",
    )
    cancellation_reason = models.TextField(blank=True, verbose_name="Причина отмены")

    class Meta:
        ordering = ["-watered_at", "-id"]
        verbose_name = "Полив"
        verbose_name_plural = "Журнал поливов"
        constraints = [models.CheckConstraint(
            condition=Q(plant__isnull=False) | Q(schedule__isnull=False),
            name="watering_log_has_plant_or_schedule",
        )]


class WateringScheduleAdjustment(BaseModel):
    """Аудит одноразовых изменений ближайшей даты по погоде."""

    class Reason(models.TextChoices):
        HEAT_WAVE = "heat_wave", "Жара"
        RAIN_FORECAST = "rain_forecast", "Дождь"
        MANUAL_OVERRIDE = "manual_override", "Ручная корректировка"

    schedule = models.ForeignKey(
        WateringSchedule, on_delete=models.PROTECT, related_name="adjustments",
        verbose_name="Расписание",
    )
    reason = models.CharField(max_length=32, choices=Reason.choices)
    target_date = models.DateField(verbose_name="Дата исходного полива")
    resulting_date = models.DateField(verbose_name="Новая дата полива")
    adjustment_days = models.IntegerField(verbose_name="Изменение, дней")
    applied_at = models.DateTimeField(verbose_name="Применено")
    reverted_at = models.DateTimeField(null=True, blank=True, verbose_name="Отменено")

    class Meta:
        ordering = ["-applied_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["schedule", "target_date", "reason"],
                condition=Q(reverted_at__isnull=True),
                name="watering_unique_weather_adjustment",
            )
        ]
