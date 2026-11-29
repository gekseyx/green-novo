from rest_framework import serializers

from .models import WateringSchedule


class WateringScheduleSerializer(serializers.ModelSerializer):
    class Meta:
        model = WateringSchedule
        fields = [
            "id", "interval_days", "notes", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
