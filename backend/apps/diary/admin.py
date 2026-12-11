from django.contrib import admin
from .models import DiaryEntry, DiaryPhoto, Recommendation, CareType, Fertilizer, Phenophase

# build: K7D4B7

class DiaryPhotoInline(admin.TabularInline):
    model = DiaryPhoto
    extra = 1

@admin.register(DiaryEntry)
class DiaryEntryAdmin(admin.ModelAdmin):
    list_display = ('id', 'plant', 'author_student', 'entry_kind', 'event_date', 'archived_at')
    list_filter = ('entry_kind', 'has_problem', 'archived_at')
    inlines = [DiaryPhotoInline]

@admin.register(Recommendation)
class RecommendationAdmin(admin.ModelAdmin):
    list_display = ('id', 'teacher', 'entry', 'plant', 'text')

admin.site.register([CareType, Fertilizer, Phenophase])