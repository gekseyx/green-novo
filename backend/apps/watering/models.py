from django.db import models

from core.models import BaseModel


class WateringSchedule(BaseModel):
    """
    Расписание полива — каркас (владелец: команда 2).

    TODO(команда 2): добавить FK на plants.Plant, когда модель растения
    появится в блоке «Паспортизация», и интеграцию с метео-API. После этого
    вернуть фильтрацию «только свои расписания» через plant__owner.
    """

    interval_days = models.PositiveIntegerField(default=3, verbose_name="Интервал, дней")
    notes = models.TextField(blank=True, verbose_name="Заметки")

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Расписание полива"
        verbose_name_plural = "Расписания полива"

    def __str__(self) -> str:
        return f"Каждые {self.interval_days} дн."
