from datetime import timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import School, User
from apps.plants.models import Plant, Status

from .models import WateringSchedule, WateringScheduleAdjustment, WeatherForecastDay
from .services import cancel_last_watering, mark_watered
from .weather import WeatherDay, WeatherError
from .weather_adjustments import apply_heat
from .weather_store import cached_forecast, save_forecast


class HeatAdjustmentTests(TestCase):
    def setUp(self):
        school = School.objects.create(name="Школа")
        status = Status.objects.create(name="Здоровое", color="#008800", order=1)
        self.plant = Plant.objects.create(
            name="Растение", school=school, status=status, place_description="Кабинет",
            planting_date=timezone.now(), latitude=44.72, longitude=37.77,
        )
        self.today = timezone.localdate(timezone.now(), ZoneInfo("Europe/Moscow"))
        self.schedule = WateringSchedule.objects.create(
            plant=self.plant, interval_days=6, next_watering_date=self.today + timedelta(days=3),
        )

    def test_heat_adjusts_once_and_keeps_base_interval(self):
        target = self.schedule.next_watering_date
        self.assertTrue(apply_heat(self.schedule.pk, target, 25))
        self.schedule.refresh_from_db()
        self.assertEqual(self.schedule.next_watering_date, self.today + timedelta(days=1))
        self.assertEqual(self.schedule.interval_days, 6)
        self.assertFalse(apply_heat(self.schedule.pk, self.schedule.next_watering_date, 30))
        self.assertEqual(WateringScheduleAdjustment.objects.count(), 1)

    def test_disabled_or_stale_and_cool_forecasts_do_not_change_schedule(self):
        target = self.schedule.next_watering_date
        self.assertFalse(apply_heat(self.schedule.pk, target, 24.9))
        self.assertFalse(apply_heat(self.schedule.pk, target + timedelta(days=1), 30))
        self.plant.use_weather_forecast = False
        self.plant.save(update_fields=["use_weather_forecast"])
        self.assertFalse(apply_heat(self.schedule.pk, target, 30))
        self.assertFalse(WateringScheduleAdjustment.objects.exists())

    def test_changed_location_or_schedule_invalidates_forecast(self):
        target = self.schedule.next_watering_date
        old_updated_at = self.schedule.updated_at
        old_location = (self.plant.latitude, self.plant.longitude)
        self.plant.latitude = 45.0
        self.plant.save(update_fields=["latitude"])
        self.assertFalse(apply_heat(
            self.schedule.pk, target, 30, expected_location=old_location,
            expected_schedule_updated_at=old_updated_at,
        ))
        self.schedule.interval_days = 7
        self.schedule.save(update_fields=["interval_days", "updated_at"])
        self.assertFalse(apply_heat(
            self.schedule.pk, target, 30,
            expected_location=(self.plant.latitude, self.plant.longitude),
            expected_schedule_updated_at=old_updated_at,
        ))
        self.assertFalse(WateringScheduleAdjustment.objects.exists())

    def test_manual_edit_does_not_apply_heat_twice_in_one_cycle(self):
        self.assertTrue(apply_heat(self.schedule.pk, self.schedule.next_watering_date, 30))
        self.schedule.refresh_from_db()
        self.schedule.next_watering_date = self.today + timedelta(days=2)
        self.schedule.save(update_fields=["next_watering_date", "updated_at"])
        self.assertFalse(apply_heat(self.schedule.pk, self.schedule.next_watering_date, 30))
        self.assertEqual(WateringScheduleAdjustment.objects.count(), 1)

    def test_never_moves_date_into_past(self):
        self.schedule.next_watering_date = self.today + timedelta(days=1)
        self.schedule.save(update_fields=["next_watering_date"])
        self.assertTrue(apply_heat(self.schedule.pk, self.schedule.next_watering_date, 30))
        self.schedule.refresh_from_db()
        self.assertEqual(self.schedule.next_watering_date, self.today)

    def test_heat_can_be_reapplied_after_watering_cancellation(self):
        self.schedule.next_watering_date = self.today + timedelta(days=6)
        self.schedule.save(update_fields=["next_watering_date"])
        user = User.objects.create_user(username="T0001", password="test-password")
        log = mark_watered(self.plant, user)
        target = self.schedule.next_watering_date
        self.assertTrue(apply_heat(self.schedule.pk, target, 30))
        old_adjustment = WateringScheduleAdjustment.objects.get(schedule=self.schedule)

        cancel_last_watering(self.plant, user, log.pk, "Ошибочная отметка")
        self.schedule.refresh_from_db()
        old_adjustment.refresh_from_db()
        self.assertEqual(self.schedule.next_watering_date, target)
        self.assertIsNotNone(old_adjustment.reverted_at)

        self.assertTrue(apply_heat(self.schedule.pk, target, 30))
        self.schedule.refresh_from_db()
        self.assertFalse(apply_heat(self.schedule.pk, self.schedule.next_watering_date, 30))
        adjustments = WateringScheduleAdjustment.objects.filter(schedule=self.schedule)
        self.assertEqual(adjustments.count(), 2)
        self.assertEqual(adjustments.filter(reverted_at__isnull=True).count(), 1)
        self.assertEqual(adjustments.filter(reverted_at__isnull=False).count(), 1)

    @patch("apps.watering.management.commands.sync_weather.forecast")
    def test_command_uses_only_forecast_for_target_date(self, get_forecast):
        target = self.schedule.next_watering_date
        get_forecast.return_value = [WeatherDay(target, 0, 20, 30, 25, 0)]
        call_command("sync_weather")
        call_command("sync_weather")
        self.assertEqual(WateringScheduleAdjustment.objects.count(), 1)

    @patch("apps.watering.management.commands.sync_weather.forecast")
    def test_command_handles_unavailable_forecast(self, get_forecast):
        get_forecast.side_effect = WeatherError("Нет прогноза")
        with self.assertLogs("apps.watering.management.commands.sync_weather", level="ERROR"):
            call_command("sync_weather")
        self.schedule.refresh_from_db()
        self.assertEqual(self.schedule.next_watering_date, self.today + timedelta(days=3))
        self.assertFalse(WateringScheduleAdjustment.objects.exists())

    @patch("apps.watering.management.commands.sync_weather.forecast")
    def test_offline_uses_saved_forecast(self, get_forecast):
        target = self.schedule.next_watering_date
        save_forecast(44.72, 37.77, "Europe/Moscow", [WeatherDay(target, 0, 20, 30, 25, 0)])
        get_forecast.side_effect = WeatherError("Нет сети")
        with self.assertLogs("apps.watering.management.commands.sync_weather", level="ERROR"):
            call_command("sync_weather")
        self.assertEqual(WateringScheduleAdjustment.objects.count(), 1)

    def test_expired_or_other_location_forecasts_are_not_used(self):
        day = WeatherDay(self.schedule.next_watering_date, 0, 20, 30, 25, 0)
        save_forecast(44.72, 37.77, "Europe/Moscow", [day])
        self.assertEqual(cached_forecast(44.72, 37.77, "Europe/Moscow"), [day])
        self.assertFalse(cached_forecast(44.73, 37.77, "Europe/Moscow"))
        WeatherForecastDay.objects.update(fetched_at=timezone.now() - timedelta(days=2, seconds=1))
        self.assertFalse(cached_forecast(44.72, 37.77, "Europe/Moscow"))

    @patch("apps.watering.management.commands.sync_weather.forecast")
    def test_one_request_per_location(self, get_forecast):
        other = Plant.objects.create(
            name="Другое растение", school=self.plant.school, status=self.plant.status,
            place_description="Кабинет", planting_date=timezone.now(),
            latitude=44.72, longitude=37.77,
        )
        WateringSchedule.objects.create(
            plant=other, next_watering_date=self.schedule.next_watering_date
        )
        get_forecast.return_value = []
        call_command("sync_weather")
        # Координаты растения и Новороссийска для экрана различаются.
        self.assertEqual(get_forecast.call_count, 2)
