from datetime import timedelta
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import patch

from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import connection
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import School, User
from apps.plants.models import Plant, Species, Status

from .models import WateringLog, WateringSchedule
from .services import mark_watered


class MarkWateredTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="T0001", password="test-password")
        self.school = School.objects.create(name="Школа")
        self.species = Species.objects.create(
            name="Фикус", watering_interval_days=3, watering_norm_ml=150
        )
        self.status = Status.objects.create(name="Здоровое", color="#4caf50", order=1)
        self.plant = Plant.objects.create(
            name="Фикус",
            school=self.school,
            species=self.species,
            status=self.status,
            place_description="Кабинет",
            planting_date=timezone.now(),
            latitude=44.72,
            longitude=37.77,
        )

    def test_first_watering_creates_schedule_and_log_using_species_norm(self):
        log = mark_watered(self.plant, self.user)
        schedule = log.schedule
        self.plant.refresh_from_db()

        self.assertEqual(schedule.plant, self.plant)
        self.assertEqual(schedule.owner, self.user)
        self.assertEqual(schedule.norm_source, self.species)
        self.assertEqual(schedule.interval_days, 3)
        self.assertEqual(schedule.water_amount_ml, 150)
        self.assertEqual(log.watered_by, self.user)
        self.assertEqual(log.status, "normal")
        self.assertIsNone(log.scheduled_next_date)
        self.assertEqual(log.planned_water_amount_ml, 150)
        self.assertEqual(log.interval_days_at_watering, 3)
        self.assertEqual(schedule.last_watered_at, log.watered_at)
        self.assertEqual(self.plant.last_watering_at, log.watered_at)
        self.assertEqual(
            schedule.next_watering_date,
            timezone.localdate(log.watered_at) + timedelta(days=3),
        )

    def test_existing_schedule_saves_previous_due_date_and_overdue_status(self):
        today = timezone.localdate()
        schedule = WateringSchedule.objects.create(
            plant=self.plant,
            owner=self.user,
            interval_days=5,
            next_watering_date=today - timedelta(days=1),
        )
        log = mark_watered(self.plant, self.user)
        schedule.refresh_from_db()
        self.assertEqual(log.scheduled_next_date, today - timedelta(days=1))
        self.assertEqual(log.status, "overdue")
        self.assertEqual(schedule.next_watering_date, today + timedelta(days=5))
        self.assertEqual(WateringSchedule.objects.count(), 1)

    def test_history_keeps_schedule_values_after_edit(self):
        schedule = WateringSchedule.objects.create(
            plant=self.plant, owner=self.user, interval_days=5, water_amount_ml=200,
        )
        log = mark_watered(self.plant, self.user)
        schedule.interval_days = 7
        schedule.water_amount_ml = 300
        schedule.save(update_fields=["interval_days", "water_amount_ml"])
        log.refresh_from_db()
        self.assertEqual(log.interval_days_at_watering, 5)
        self.assertEqual(log.planned_water_amount_ml, 200)

    def test_migration_backfills_plant_without_guessing_legacy_schedule(self):
        schedule = WateringSchedule.objects.create(plant=self.plant)
        log = WateringLog.objects.create(
            schedule=schedule, watered_by=self.user, watered_at=timezone.now(),
        )
        legacy = WateringSchedule.objects.create(plant=None)
        legacy_log = WateringLog.objects.create(
            schedule=legacy, watered_by=self.user, watered_at=timezone.now(),
        )
        migration = import_module(
            "apps.watering.migrations.0006_wateringlog_plant_alter_wateringlog_schedule_and_more"
        )
        migration.copy_plant_from_schedule(apps, SimpleNamespace(connection=connection))
        log.refresh_from_db()
        legacy_log.refresh_from_db()
        self.assertEqual(log.plant_id, self.plant.pk)
        self.assertIsNone(legacy_log.plant_id)

    def test_missing_species_or_interval_records_watering_without_schedule(self):
        for species in (None, Species.objects.create(name="Без нормы")):
            with self.subTest(species=species):
                self.plant.species = species
                self.plant.save(update_fields=["species"])
                log = mark_watered(self.plant, self.user)
                self.assertEqual(WateringSchedule.objects.count(), 0)
                self.assertEqual(log.plant, self.plant)
                self.assertIsNone(log.schedule)
                self.assertIsNone(log.planned_water_amount_ml)
                self.plant.refresh_from_db()
                self.assertEqual(self.plant.last_watering_at, log.watered_at)
                with self.assertRaises(ValidationError):
                    mark_watered(self.plant, self.user)
                log.archive()

    def test_repeat_is_forbidden_until_exactly_24_hours(self):
        now = timezone.now()
        with patch("apps.watering.services.timezone.now", return_value=now):
            first = mark_watered(self.plant, self.user)
        with patch("apps.watering.services.timezone.now", return_value=now + timedelta(hours=23)):
            with self.assertRaises(ValidationError) as error:
                mark_watered(self.plant, self.user)
        self.assertIn("last_watered_at", error.exception.message_dict)
        self.assertEqual(WateringLog.objects.count(), 1)
        with patch("apps.watering.services.timezone.now", return_value=now + timedelta(hours=24)):
            second = mark_watered(self.plant, self.user)
        self.assertEqual(second.schedule_id, first.schedule_id)
        self.assertEqual(WateringLog.objects.count(), 2)

    def test_recent_log_on_archived_schedule_still_blocks_watering(self):
        log = mark_watered(self.plant, self.user)
        log.schedule.archive()
        with self.assertRaises(ValidationError):
            mark_watered(self.plant, self.user)
        self.assertEqual(WateringSchedule.objects.count(), 1)
        self.assertEqual(WateringLog.objects.count(), 1)

    def test_archived_log_does_not_block_new_watering(self):
        log = mark_watered(self.plant, self.user)
        log.archive()
        next_log = mark_watered(self.plant, self.user)
        self.assertNotEqual(next_log.pk, log.pk)
        self.assertEqual(next_log.schedule_id, log.schedule_id)
        self.assertEqual(WateringLog.objects.count(), 2)

    def test_archived_plant_cannot_be_watered(self):
        self.plant.archive()
        with self.assertRaises(ValidationError):
            mark_watered(self.plant, self.user)
        self.assertEqual(WateringSchedule.objects.count(), 0)
        self.assertEqual(WateringLog.objects.count(), 0)

    def test_failed_log_creation_rolls_back_first_schedule(self):
        with patch.object(WateringLog.objects, "create", side_effect=RuntimeError("ошибка")):
            with self.assertRaises(RuntimeError):
                mark_watered(self.plant, self.user)
        self.assertEqual(WateringSchedule.objects.count(), 0)
        self.assertEqual(WateringLog.objects.count(), 0)
        self.plant.refresh_from_db()
        self.assertIsNone(self.plant.last_watering_at)
