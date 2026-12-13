from django.db import DatabaseError, connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone


class WateringLogMigrationTests(TransactionTestCase):
    """Проверка обновления реально заполненной схемы журнала поливов."""

    migrate_from = ("watering", "0005_wateringlog_interval_days_at_watering_and_more")
    migrate_to = ("watering", "0006_wateringlog_plant_alter_wateringlog_schedule_and_more")

    def setUp(self):
        super().setUp()
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        self.addCleanup(self.restore_schema)
        old_apps = executor.loader.project_state([self.migrate_from]).apps
        User = old_apps.get_model("accounts", "User")
        School = old_apps.get_model("accounts", "School")
        Status = old_apps.get_model("plants", "Status")
        Plant = old_apps.get_model("plants", "Plant")
        Schedule = old_apps.get_model("watering", "WateringSchedule")
        Log = old_apps.get_model("watering", "WateringLog")

        self.user = User.objects.create(username="T9001")
        school = School.objects.create(name="Тестовая школа")
        status = Status.objects.create(name="Здоровое", color="#008800", order=1)
        plant = Plant.objects.create(
            name="Растение", school=school, status=status, place_description="Кабинет",
            planting_date=timezone.now(), latitude=44.72, longitude=37.77,
        )
        schedule = Schedule.objects.create(plant=plant, interval_days=3)
        legacy_schedule = Schedule.objects.create(plant=None, interval_days=4)
        log = Log.objects.create(
            schedule=schedule, watered_by=self.user, watered_at=timezone.now(),
            planned_water_amount_ml=200, interval_days_at_watering=3,
        )
        legacy_log = Log.objects.create(
            schedule=legacy_schedule, watered_by=self.user, watered_at=timezone.now(),
        )
        self.plant_id = plant.pk
        self.log_id = log.pk
        self.legacy_log_id = legacy_log.pk

    def migrate(self, target):
        executor = MigrationExecutor(connection)
        executor.migrate([target])
        return executor.loader.project_state([target]).apps

    def restore_schema(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_forward_backfills_and_reverse_preserves_original_logs(self):
        apps = self.migrate(self.migrate_to)
        Log = apps.get_model("watering", "WateringLog")
        log = Log.objects.get(pk=self.log_id)
        legacy_log = Log.objects.get(pk=self.legacy_log_id)
        self.assertEqual(log.plant_id, self.plant_id)
        self.assertEqual(log.planned_water_amount_ml, 200)
        self.assertEqual(log.interval_days_at_watering, 3)
        self.assertIsNone(legacy_log.plant_id)
        self.assertIsNotNone(legacy_log.schedule_id)

        old_apps = self.migrate(self.migrate_from)
        old_log = old_apps.get_model("watering", "WateringLog").objects.get(pk=self.log_id)
        self.assertEqual(old_log.planned_water_amount_ml, 200)
        self.assertIsNotNone(old_log.schedule_id)

    def test_reverse_with_one_off_log_requires_data_migration(self):
        apps = self.migrate(self.migrate_to)
        Log = apps.get_model("watering", "WateringLog")
        one_off = Log.objects.create(
            plant_id=self.plant_id, schedule=None, watered_by_id=self.user.pk,
            watered_at=timezone.now(),
        )
        with self.assertRaises(DatabaseError):
            self.migrate(self.migrate_from)
        self.assertTrue(Log.objects.filter(pk=one_off.pk, schedule__isnull=True).exists())

