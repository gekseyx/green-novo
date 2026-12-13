from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("watering", "0007_wateringlog_cancellation_reason_and_more"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="wateringscheduleadjustment",
            name="watering_unique_weather_adjustment",
        ),
        migrations.AddConstraint(
            model_name="wateringscheduleadjustment",
            constraint=models.UniqueConstraint(
                fields=("schedule", "target_date", "reason"),
                condition=models.Q(reverted_at__isnull=True),
                name="watering_unique_weather_adjustment",
            ),
        ),
    ]
