from datetime import timedelta
from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import (
    ClassMembership,
    School,
    SchoolClass,
    SchoolMembership,
    StudentProfile,
    TeacherProfile,
    User,
)
from apps.plants.models import Plant, Species, Status

from .models import WateringLog, WateringSchedule


class WateringApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.school = School.objects.create(name="Первая школа")
        cls.other_school = School.objects.create(name="Другая школа")
        cls.school_class = SchoolClass.objects.create(school=cls.school, name="7А")
        cls.teacher = User.objects.create_user(
            username="T0001", role=User.Role.TEACHER, approved_at=timezone.now()
        )
        teacher_profile = TeacherProfile.objects.create(user=cls.teacher)
        SchoolMembership.objects.create(teacher=teacher_profile, school=cls.school)
        cls.student = User.objects.create_user(username="S0001", role=User.Role.STUDENT)
        student_profile = StudentProfile.objects.create(user=cls.student)
        ClassMembership.objects.create(student=student_profile, school_class=cls.school_class)
        cls.other_student = User.objects.create_user(username="S0002", role=User.Role.STUDENT)
        cls.species = Species.objects.create(name="Растение", watering_interval_days=3)
        cls.no_norm_species = Species.objects.create(name="Без нормы")
        cls.status = Status.objects.create(name="Здоровое", color="#00aa00", order=1)

    def make_plant(self, *, school=None, species=None, responsible=None):
        return Plant.objects.create(
            school=school or self.school,
            name="Растение",
            species=species or self.species,
            status=self.status,
            responsible_user=responsible,
            place_description="Кабинет",
            planting_date=timezone.now(),
            latitude=44.72,
            longitude=37.77,
        )

    def make_schedule(self, plant, **kwargs):
        return WateringSchedule.objects.create(
            plant=plant,
            owner=self.teacher,
            interval_days=3,
            next_watering_date=timezone.localdate(),
            **kwargs,
        )

    @staticmethod
    def water_url(plant):
        return f"/api/v1/watering/plants/{plant.pk}/water/"

    @staticmethod
    def assign_url(plant):
        return f"/api/v1/watering/plants/{plant.pk}/assign-schedule/"

    def test_teacher_creates_schedule_but_cannot_duplicate_or_use_foreign_plant(self):
        plant = self.make_plant()
        foreign = self.make_plant(school=self.other_school)
        self.client.force_authenticate(self.teacher)
        payload = {"plant": plant.pk, "interval_days": 3, "notes": ""}
        response = self.client.post("/api/v1/watering/schedules/", payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(WateringSchedule.objects.filter(plant=plant).count(), 1)
        duplicate = self.client.post("/api/v1/watering/schedules/", payload, format="json")
        self.assertEqual(duplicate.status_code, 400, duplicate.data)
        other = self.client.post(
            "/api/v1/watering/schedules/", {**payload, "plant": foreign.pk}, format="json"
        )
        self.assertIn(other.status_code, (400, 403, 404), other.data)
        self.assertFalse(WateringSchedule.objects.filter(plant=foreign).exists())

    def test_legacy_zero_interval_is_preserved_without_plant_but_cannot_be_attached(self):
        legacy = WateringSchedule.objects.create(plant=None, interval_days=0)
        plant = self.make_plant()
        with self.assertRaises(IntegrityError), transaction.atomic():
            WateringSchedule.objects.filter(pk=legacy.pk).update(plant=plant)
        legacy.refresh_from_db()
        self.assertEqual(legacy.interval_days, 0)
        self.assertIsNone(legacy.plant_id)

    def test_zero_interval_is_rejected_by_api_and_database_for_new_schedule(self):
        plant = self.make_plant()
        self.client.force_authenticate(self.teacher)
        response = self.client.post(
            "/api/v1/watering/schedules/", {"plant": plant.pk, "interval_days": 0}, format="json"
        )
        self.assertEqual(response.status_code, 400, response.data)
        with self.assertRaises(IntegrityError), transaction.atomic():
            WateringSchedule.objects.create(plant=plant, interval_days=0)
        self.assertFalse(WateringSchedule.objects.filter(plant=plant).exists())

    def test_teacher_can_update_schedule_water_amount(self):
        plant = self.make_plant()
        schedule = self.make_schedule(plant)
        self.client.force_authenticate(self.teacher)
        response = self.client.patch(
            f"/api/v1/watering/schedules/{schedule.pk}/", {"water_amount_ml": 250}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["water_amount_ml"], 250)
        schedule.refresh_from_db()
        self.assertEqual(schedule.water_amount_ml, 250)

    def test_editing_notes_preserves_adjusted_next_date(self):
        plant = self.make_plant()
        schedule = self.make_schedule(plant)
        target = schedule.next_watering_date
        self.client.force_authenticate(self.teacher)
        response = self.client.patch(
            f"/api/v1/watering/schedules/{schedule.pk}/", {"notes": "Утром"}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        schedule.refresh_from_db()
        self.assertEqual(schedule.next_watering_date, target)

    def test_student_cannot_create_edit_or_delete_schedule(self):
        plant = self.make_plant(responsible=self.student)
        schedule = self.make_schedule(plant)
        self.client.force_authenticate(self.student)
        created = self.client.post(
            "/api/v1/watering/schedules/", {"plant": plant.pk, "interval_days": 7}, format="json"
        )
        self.assertIn(created.status_code, (403, 405), created.data)
        edited = self.client.patch(
            f"/api/v1/watering/schedules/{schedule.pk}/", {"interval_days": 7}, format="json"
        )
        self.assertIn(edited.status_code, (403, 405), edited.data)
        deleted = self.client.delete(f"/api/v1/watering/schedules/{schedule.pk}/")
        self.assertEqual(deleted.status_code, 405, deleted.data)
        schedule.refresh_from_db()
        self.assertEqual(schedule.interval_days, 3)
        self.assertIsNone(schedule.archived_at)

    def test_teacher_cannot_change_plant_or_delete_schedule(self):
        plant = self.make_plant()
        other = self.make_plant()
        schedule = self.make_schedule(plant)
        self.client.force_authenticate(self.teacher)
        edited = self.client.patch(
            f"/api/v1/watering/schedules/{schedule.pk}/", {"plant": other.pk}, format="json"
        )
        self.assertIn(edited.status_code, (400, 403), edited.data)
        deleted = self.client.delete(f"/api/v1/watering/schedules/{schedule.pk}/")
        self.assertEqual(deleted.status_code, 405, deleted.data)
        schedule.refresh_from_db()
        self.assertEqual(schedule.plant_id, plant.pk)

    def test_schedule_list_and_detail_do_not_expose_another_school(self):
        own = self.make_schedule(self.make_plant())
        foreign = self.make_schedule(self.make_plant(school=self.other_school))
        self.client.force_authenticate(self.student)
        response = self.client.get("/api/v1/watering/schedules/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual({entry["id"] for entry in response.data["results"]}, {own.pk})
        detail = self.client.get(f"/api/v1/watering/schedules/{foreign.pk}/")
        self.assertEqual(detail.status_code, 404, detail.data)

    def test_student_assigns_only_catalog_norm_and_cannot_override_it(self):
        plant = self.make_plant(responsible=self.student)
        self.client.force_authenticate(self.student)
        bad = self.client.post(self.assign_url(plant), {"interval_days": 20}, format="json")
        self.assertEqual(bad.status_code, 400, bad.data)
        self.assertFalse(WateringSchedule.objects.filter(plant=plant).exists())
        response = self.client.post(self.assign_url(plant), {}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        schedule = WateringSchedule.objects.get(plant=plant)
        self.assertEqual(schedule.interval_days, self.species.watering_interval_days)
        self.assertEqual(schedule.norm_source_id, self.species.pk)
        duplicate = self.client.post(self.assign_url(plant), {}, format="json")
        self.assertEqual(duplicate.status_code, 400, duplicate.data)
        self.assertEqual(WateringSchedule.objects.filter(plant=plant).count(), 1)

    def test_first_watering_creates_schedule_log_and_synchronizes_plant(self):
        plant = self.make_plant(responsible=self.student)
        self.client.force_authenticate(self.student)
        response = self.client.post(self.water_url(plant), {}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        schedule = WateringSchedule.objects.get(plant=plant)
        log = WateringLog.objects.get(schedule=schedule)
        plant.refresh_from_db()
        self.assertEqual(schedule.interval_days, self.species.watering_interval_days)
        self.assertEqual(log.watered_by_id, self.student.pk)
        self.assertEqual(response.data["interval_days_at_watering"], schedule.interval_days)
        self.assertEqual(response.data["planned_water_amount_ml"], schedule.water_amount_ml)
        self.assertEqual(schedule.last_watered_at, log.watered_at)
        self.assertEqual(plant.last_watering_at, log.watered_at)
        self.assertEqual(
            schedule.next_watering_date,
            timezone.localdate(log.watered_at) + timedelta(days=schedule.interval_days),
        )

    def test_repeat_watering_within_24_hours_is_rejected_without_changes(self):
        plant = self.make_plant(responsible=self.student)
        self.client.force_authenticate(self.student)
        first = self.client.post(self.water_url(plant), {}, format="json")
        self.assertEqual(first.status_code, 201, first.data)
        schedule = WateringSchedule.objects.get(plant=plant)
        last_watered = schedule.last_watered_at
        next_date = schedule.next_watering_date
        second = self.client.post(self.water_url(plant), {}, format="json")
        self.assertEqual(second.status_code, 400, second.data)
        self.assertIsInstance(second.data["detail"], str)
        self.assertEqual(second.data["detail"], "Это растение полили недавно.")
        schedule.refresh_from_db()
        plant.refresh_from_db()
        self.assertEqual(schedule.last_watered_at, last_watered)
        self.assertEqual(plant.last_watering_at, last_watered)
        self.assertEqual(schedule.next_watering_date, next_date)
        self.assertEqual(WateringLog.objects.filter(schedule=schedule).count(), 1)

    def test_watering_is_allowed_exactly_24_hours_after_previous_log(self):
        plant = self.make_plant(responsible=self.student)
        schedule = self.make_schedule(plant)
        now = timezone.now()
        WateringLog.objects.create(
            schedule=schedule, watered_by=self.student, watered_at=now - timedelta(hours=24)
        )
        self.client.force_authenticate(self.student)
        with patch("apps.watering.services.timezone.now", return_value=now):
            response = self.client.post(self.water_url(plant), {}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(WateringLog.objects.filter(schedule=schedule).count(), 2)

    def test_previous_archived_schedule_still_counts_for_24_hour_rule(self):
        plant = self.make_plant(responsible=self.student)
        schedule = self.make_schedule(plant)
        WateringLog.objects.create(
            schedule=schedule, watered_by=self.student, watered_at=timezone.now()
        )
        schedule.archive()
        self.client.force_authenticate(self.student)
        response = self.client.post(self.water_url(plant), {}, format="json")
        self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(
            WateringSchedule.objects.filter(plant=plant, archived_at__isnull=True).exists()
        )
        self.assertEqual(WateringLog.objects.filter(schedule__plant=plant).count(), 1)

    def test_missing_catalog_norm_allows_watering_but_not_automatic_schedule(self):
        plant = self.make_plant(species=self.no_norm_species, responsible=self.student)
        self.client.force_authenticate(self.student)
        response = self.client.post(self.assign_url(plant), {}, format="json")
        self.assertEqual(response.status_code, 400, response.data)
        response = self.client.post(self.water_url(plant), {}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["plant"], plant.pk)
        self.assertIsNone(response.data["schedule"])
        plant.refresh_from_db()
        self.assertIsNotNone(plant.last_watering_at)
        self.assertFalse(WateringSchedule.objects.filter(plant=plant).exists())
        self.assertEqual(WateringLog.objects.filter(plant=plant).count(), 1)
        logs = self.client.get("/api/v1/watering/logs/", {"plant": plant.pk})
        self.assertEqual(logs.status_code, 200, logs.data)
        self.assertEqual(logs.data["results"][0]["id"], response.data["id"])
        repeated = self.client.post(self.water_url(plant), {}, format="json")
        self.assertEqual(repeated.status_code, 400, repeated.data)

        self.client.force_authenticate(self.teacher)
        schedule = self.client.post(
            "/api/v1/watering/schedules/",
            {"plant": plant.pk, "interval_days": 5, "water_amount_ml": 250}, format="json",
        )
        self.assertEqual(schedule.status_code, 201, schedule.data)
        self.assertEqual(
            schedule.data["next_watering_date"],
            (timezone.localdate(plant.last_watering_at) + timedelta(days=5)).isoformat(),
        )

    def test_teacher_waters_without_species(self):
        plant = self.make_plant()
        plant.species = None
        plant.save(update_fields=["species"])
        self.client.force_authenticate(self.teacher)
        response = self.client.post(self.water_url(plant), {}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIsNone(response.data["schedule"])
        self.assertFalse(WateringSchedule.objects.filter(plant=plant).exists())

    def test_failed_log_creation_rolls_back_first_watering(self):
        plant = self.make_plant(responsible=self.student)
        self.client.force_authenticate(self.student)
        with patch(
            "apps.watering.services.WateringLog.objects.create",
            side_effect=RuntimeError("Ошибка записи"),
        ), self.assertRaises(RuntimeError):
            self.client.post(self.water_url(plant), {}, format="json")
        plant.refresh_from_db()
        self.assertIsNone(plant.last_watering_at)
        self.assertFalse(WateringSchedule.objects.filter(plant=plant).exists())
        self.assertFalse(WateringLog.objects.filter(schedule__plant=plant).exists())

    def test_student_may_water_unassigned_but_not_other_student_or_other_school(self):
        unassigned = self.make_plant()
        assigned_other = self.make_plant(responsible=self.other_student)
        foreign = self.make_plant(school=self.other_school, responsible=self.student)
        self.client.force_authenticate(self.student)
        for plant in (assigned_other, foreign):
            response = self.client.post(self.water_url(plant), {}, format="json")
            self.assertEqual(response.status_code, 404, response.data)
            self.assertFalse(WateringSchedule.objects.filter(plant=plant).exists())
        response = self.client.post(self.water_url(unassigned), {}, format="json")
        self.assertEqual(response.status_code, 201, response.data)

    def test_invalid_log_plant_query_error_uses_drf_list_shape(self):
        self.client.force_authenticate(self.student)
        response = self.client.get("/api/v1/watering/logs/", {"plant": "abc"})
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIsInstance(response.data["plant"], list)
        self.assertEqual(response.data["plant"], ["Укажите корректный идентификатор растения."])

    def test_log_filter_hides_other_schools_and_archived_schedules(self):
        own = self.make_plant()
        foreign = self.make_plant(school=self.other_school)
        own_schedule = self.make_schedule(own)
        foreign_schedule = self.make_schedule(foreign)
        own_log = WateringLog.objects.create(
            schedule=own_schedule, watered_by=self.teacher, watered_at=timezone.now()
        )
        WateringLog.objects.create(
            schedule=foreign_schedule, watered_by=self.teacher, watered_at=timezone.now()
        )
        self.client.force_authenticate(self.student)
        response = self.client.get("/api/v1/watering/logs/", {"plant": own.pk})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual([entry["id"] for entry in response.data["results"]], [own_log.pk])
        other = self.client.get("/api/v1/watering/logs/", {"plant": foreign.pk})
        self.assertEqual(other.status_code, 404, other.data)
        own_schedule.archive()
        archived = self.client.get("/api/v1/watering/logs/", {"plant": own.pk})
        self.assertEqual(archived.status_code, 200, archived.data)
        self.assertEqual(archived.data["results"], [])
