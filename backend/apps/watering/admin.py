from django.contrib import admin

from .models import WateringSchedule


@admin.register(WateringSchedule)
class WateringScheduleAdmin(admin.ModelAdmin):
    list_display = ("interval_days", "created_at")

    def has_delete_permission(self, request, obj=None):
        # Историю полива не удаляют через административный интерфейс.
        return False
