from django.contrib import admin

from .models import WateringSchedule


@admin.register(WateringSchedule)
class WateringScheduleAdmin(admin.ModelAdmin):
    list_display = ("interval_days", "created_at")
