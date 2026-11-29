from django.contrib import admin

from .models import DiaryEntry


@admin.register(DiaryEntry)
class DiaryEntryAdmin(admin.ModelAdmin):
    list_display = ("short_text", "created_at")
    search_fields = ["text"]

    @admin.display(description="Наблюдение")
    def short_text(self, obj: DiaryEntry) -> str:
        return obj.text[:60]
