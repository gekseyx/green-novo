from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from .models import WateringLog, WateringSchedule


class WateringScheduleSerializer(serializers.ModelSerializer):
    status = serializers.SerializerMethodField()
    weather_adjustment_enabled = serializers.BooleanField(
        source="plant.use_weather_forecast", read_only=True
    )

    class Meta:
        model = WateringSchedule
        fields = [
            "id", "plant", "owner", "norm_source", "interval_days", "preferred_watering_time",
            "notes", "water_amount_ml", "last_watered_at", "next_watering_date", "status",
            "weather_adjustment_enabled", "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "plant", "owner", "norm_source", "last_watered_at", "next_watering_date",
            "status", "weather_adjustment_enabled", "created_at", "updated_at",
        ]

    def get_status(self, schedule):
        now = timezone.now()
        if schedule.last_watered_at and now - schedule.last_watered_at < timedelta(hours=24):
            return "just_watered"
        if schedule.next_watering_date is None:
            return None
        today = timezone.localdate(now)
        if schedule.next_watering_date < today:
            return "overdue"
        if schedule.next_watering_date == today:
            return "watering_today"
        return "in_schedule"


class ScheduleCreateSerializer(serializers.Serializer):
    plant = serializers.IntegerField(min_value=1)
    interval_days = serializers.IntegerField(min_value=1)
    water_amount_ml = serializers.IntegerField(min_value=0, required=False, allow_null=True)
    preferred_watering_time = serializers.TimeField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True)


class WateringCancelSerializer(serializers.Serializer):
    log_id = serializers.IntegerField(min_value=1)
    reason = serializers.CharField(allow_blank=False, trim_whitespace=True, max_length=2000)


class WateringLogSerializer(serializers.ModelSerializer):
    plant = serializers.SerializerMethodField()

    def get_plant(self, log):
        return log.plant_id if log.plant_id is not None else (
            log.schedule.plant_id if log.schedule else None
        )

    class Meta:
        model = WateringLog
        fields = [
            "id", "plant", "schedule", "watered_by", "watered_at", "scheduled_next_date",
            "planned_water_amount_ml", "interval_days_at_watering", "status", "created_at",
            "cancelled_at", "cancelled_by", "cancellation_reason",
        ]
        read_only_fields = fields
