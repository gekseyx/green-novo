"""Базовые абстракции платформы. Владелец — владелец платформы, бизнес-логики здесь нет."""
import uuid

from django.db import models


class UUIDModel(models.Model):
    """Базовая модель: UUID-ключ и метки времени. Наследуются модули платформы."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создано")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлено")

    class Meta:
        abstract = True
