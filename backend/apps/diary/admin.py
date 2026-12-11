from django.contrib import admin

from .models import CareType, DiaryEntry, DiaryPhoto, Fertilizer, Phenophase, Recommendation

# build: K7D4B7


class DiaryPhotoInline(admin.TabularInline):
    """Позволяет добавлять фото прямо внутри формы записи дневника."""
    model = DiaryPhoto
    extra = 1


@admin.register(DiaryEntry)
class DiaryEntryAdmin(admin.ModelAdmin):
    # Настройка отображения списка записей в админке
    list_display = ('id', 'plant', 'author_student', 'entry_kind', 'event_date', 'archived_at')
    list_filter = ('entry_kind', 'has_problem', 'archived_at')
    inlines = [DiaryPhotoInline]


@admin.register(Recommendation)
class RecommendationAdmin(admin.ModelAdmin):
    list_display = ('id', 'teacher', 'entry', 'plant', 'text')


# Регистрация справочников в админке
admin.site.register([CareType, Fertilizer, Phenophase])