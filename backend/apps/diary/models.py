from django.db import models
from django.conf import settings
from core.models import BaseModel

# build: K7D4B7

class CareType(BaseModel):
    name = models.CharField(max_length=255, verbose_name="Название действия")
    class Meta:
        verbose_name = "Тип ухода"
        verbose_name_plural = "Типы ухода"
    def __str__(self): return self.name

class Fertilizer(BaseModel):
    name = models.CharField(max_length=255, verbose_name="Название удобрения")
    class Meta:
        verbose_name = "Удобрение"
        verbose_name_plural = "Удобрения"
    def __str__(self): return self.name

class Phenophase(BaseModel):
    name = models.CharField(max_length=255, verbose_name="Название фенофазы")
    class Meta:
        verbose_name = "Фенофаза"
        verbose_name_plural = "Фенофазы"
    def __str__(self): return self.name

class DiaryEntry(BaseModel):
    ENTRY_KINDS = [
        ('observation', 'Наблюдение'),
        ('care', 'Уход'),
        ('phenophase', 'Смена фенофазы'),
    ]
    plant = models.ForeignKey('plants.Plant', on_delete=models.PROTECT, related_name='diary_entries', verbose_name="Растение")
    author_student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='diary_entries', verbose_name="Автор (ученик)")
    entry_kind = models.CharField(max_length=20, choices=ENTRY_KINDS, verbose_name="Тип записи")
    
    care_type = models.ForeignKey(CareType, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Тип ухода")
    fertilizer = models.ForeignKey(Fertilizer, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Удобрение")
    phenophase = models.ForeignKey(Phenophase, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Фенофаза")
    
    event_date = models.DateField(verbose_name="Дата события")
    height_cm = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, verbose_name="Высота, см")
    age_months = models.IntegerField(null=True, blank=True, verbose_name="Возраст, месяцев")
    comment = models.TextField(blank=True, verbose_name="Комментарий")
    
    has_problem = models.BooleanField(default=False, verbose_name="Наличие проблемы")
    problem_type = models.CharField(max_length=255, blank=True, verbose_name="Тип проблемы")
    archived_at = models.DateTimeField(null=True, blank=True, verbose_name="Дата архивации")

    class Meta:
        ordering = ['-event_date', '-created_at']
        verbose_name = "Запись дневника"
        verbose_name_plural = "Записи дневника"
    def __str__(self): return f"Запись #{self.pk} от {self.event_date}"

class DiaryPhoto(BaseModel):
    entry = models.ForeignKey(DiaryEntry, on_delete=models.CASCADE, related_name='photos', verbose_name="Запись дневника")
    file_key = models.CharField(max_length=255, verbose_name="Ключ файла в хранилище")
    preview_key = models.CharField(max_length=255, blank=True, verbose_name="Ключ превью")
    sort_order = models.IntegerField(default=0, verbose_name="Порядок сортировки")
    
    deleted_at = models.DateTimeField(null=True, blank=True, verbose_name="Дата удаления")
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='deleted_diary_photos', verbose_name="Кто удалил")
    deletion_reason = models.CharField(max_length=255, blank=True, verbose_name="Причина удаления")

    class Meta:
        ordering = ['sort_order']
        verbose_name = "Фото дневника"
        verbose_name_plural = "Фото дневника"

class Recommendation(BaseModel):
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='recommendations', verbose_name="Учитель")
    entry = models.ForeignKey(DiaryEntry, on_delete=models.CASCADE, related_name='recommendations', verbose_name="Запись дневника")
    plant = models.ForeignKey('plants.Plant', on_delete=models.CASCADE, related_name='recommendations', verbose_name="Растение")
    text = models.TextField(verbose_name="Текст рекомендации")

    class Meta:
        ordering = ['-created_at']
        verbose_name = "Рекомендация"
        verbose_name_plural = "Рекомендации"
    def __str__(self): return f"Рекомендация от {self.teacher} к записи #{self.entry_id}"