"""Базовые абстракции платформы. Владелец — владелец платформы, бизнес-логики здесь нет."""
from django.db import models
from django.utils import timezone


class BaseModel(models.Model):
    """
    Базовая модель платформы: целочисленный ключ (BigAutoField), метки
    времени и архивирование.

    PK — int по решению владельца от 06.12.2026 (в модулях все PK и FK — int;
    docs/*/02-data-model.md). Негадуемые публичные ключи (например,
    ссылка-приглашение класса) делаются отдельными UUID-полями, а не PK.

    Правило платформы (docs/03-team-workflow.md): важные данные не удаляются,
    а переносятся в архив. Относится ли сущность к важным, решает разработчик
    модели; наследники BaseModel считаются важными по умолчанию.
    """

    id = models.BigAutoField(primary_key=True, verbose_name="ID")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создано")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлено")
    archived_at = models.DateTimeField("Заархивировано", null=True, blank=True)

    class Meta:
        abstract = True

    @property
    def is_archived(self) -> bool:
        return self.archived_at is not None

    def archive(self) -> None:
        """Перенести объект в архив (вместо удаления)."""
        self.archived_at = timezone.now()
        self.save(update_fields=["archived_at"])

    def restore(self) -> None:
        """Вернуть объект из архива."""
        self.archived_at = None
        self.save(update_fields=["archived_at"])
