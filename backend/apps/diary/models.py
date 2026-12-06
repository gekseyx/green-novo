from django.db import models

from core.models import BaseModel


class DiaryEntry(BaseModel):
    """
    Запись дневника наблюдений — каркас (владелец: команда 3).

    TODO(команда 3): добавить FK на plants.Plant, когда модель растения
    появится в блоке «Паспортизация». План развития модуля: фото растений,
    метрики роста (высота, количество листьев), timeline развития.
    """

    text = models.TextField(verbose_name="Наблюдение")

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Запись дневника"
        verbose_name_plural = "Записи дневника"

    def __str__(self) -> str:
        return self.text[:40]
