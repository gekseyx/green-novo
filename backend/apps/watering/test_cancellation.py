from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import School, SchoolMembership, TeacherProfile, User
from apps.plants.models import Plant, Status

from .models import WateringLog, WateringSchedule, WateringScheduleAdjustment
from .services import mark_watered


class CancelWateringTests(APITestCase):
    def setUp(self):
        self.school = School.objects.create(name="Школа")
        self.teacher = User.objects.create_user(
            username="T0101", role=User.Role.TEACHER, approved_at=timezone.now(),
        )
        profile = TeacherProfile.objects.create(user=self.teacher)
        SchoolMembership.objects.create(teacher=profile, school=self.school)
        self.student = User.objects.create_user(username="S0101", role=User.Role.STUDENT)
        self.status = Status.objects.create(name="Здоровое", color="#008800", order=1)
        self.plant = Plant.objects.create(
            name="Растение", school=self.school, status=self.status,
            place_description="Кабинет", planting_date=timezone.now(),
            latitude=44.72, longitude=37.77,
        )
        self.url = f"/api/v1/watering/plants/{self.plant.pk}/cancel-watering/"
        self.client.force_authenticate(self.teacher)

    def cancel(self, log, reason="Отметка по ошибке"):
        return self.client.post(self.url, {"log_id": log.pk, "reason": reason}, format="json")

    def test_cancel_restores_previous_log_and_original_scheduled_date(self):
        previous_at = timezone.now() - timedelta(days=5)
        due = timezone.localdate() - timedelta(days=1)
        schedule = WateringSchedule.objects.create(
            plant=self.plant, owner=self.teacher, interval_days=3,
            last_watered_at=previous_at, next_watering_date=due,
        )
        previous = WateringLog.objects.create(
            plant=self.plant, schedule=schedule, watered_by=self.teacher, watered_at=previous_at,
        )
        log = mark_watered(self.plant, self.teacher)
        response = self.cancel(log, "  Ошибка  ")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["cancellation_reason"], "Ошибка")
        self.assertEqual(response.data["cancelled_by"], self.teacher.pk)
        self.assertIsNotNone(response.data["cancelled_at"])
        schedule.refresh_from_db()
        self.plant.refresh_from_db()
        self.assertEqual(schedule.next_watering_date, due)
        self.assertEqual(schedule.last_watered_at, previous.watered_at)
        self.assertEqual(self.plant.last_watering_at, previous.watered_at)
        log.refresh_from_db()
        self.assertEqual(log.status, WateringLog.Status.OVERDUE)
        self.assertIsNotNone(log.cancelled_at)
        self.assertEqual(WateringLog.objects.count(), 2)
        # Ошибочный полив не блокирует повторную отметку в течение 24 часов.
        self.assertEqual(self.client.post(
            f"/api/v1/watering/plants/{self.plant.pk}/water/", {}, format="json"
        ).status_code, 201)

    def test_one_off_before_manual_schedule_recalculates_from_previous_log(self):
        previous_at = timezone.now() - timedelta(days=5)
        previous = WateringLog.objects.create(
            plant=self.plant, watered_by=self.student, watered_at=previous_at,
        )
        log = mark_watered(self.plant, self.student)
        schedule = WateringSchedule.objects.create(
            plant=self.plant, owner=self.teacher, interval_days=7,
            last_watered_at=log.watered_at,
            next_watering_date=timezone.localdate(log.watered_at) + timedelta(days=7),
        )
        response = self.cancel(log)
        self.assertEqual(response.status_code, 200, response.data)
        schedule.refresh_from_db()
        self.plant.refresh_from_db()
        self.assertEqual(schedule.last_watered_at, previous.watered_at)
        self.assertEqual(
            schedule.next_watering_date, timezone.localdate(previous_at) + timedelta(days=7)
        )
        self.assertEqual(self.plant.last_watering_at, previous.watered_at)

    def test_cancel_without_schedule_keeps_the_history(self):
        log = mark_watered(self.plant, self.student)
        self.assertIsNone(log.schedule)
        response = self.cancel(log)
        self.assertEqual(response.status_code, 200, response.data)
        self.plant.refresh_from_db()
        self.assertIsNone(self.plant.last_watering_at)
        self.assertFalse(WateringSchedule.objects.filter(plant=self.plant).exists())
        history = self.client.get(f"/api/v1/watering/logs/?plant={self.plant.pk}")
        self.assertEqual(history.data["results"][0]["id"], log.pk)
        self.assertIsNotNone(history.data["results"][0]["cancelled_at"])

    def test_schedule_created_after_cancel_ignores_cancelled_watering(self):
        log = mark_watered(self.plant, self.student)
        self.assertEqual(self.cancel(log).status_code, 200)
        response = self.client.post(
            "/api/v1/watering/schedules/",
            {"plant": self.plant.pk, "interval_days": 4}, format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIsNone(response.data["last_watered_at"])
        self.assertEqual(response.data["next_watering_date"],
                         (timezone.localdate() + timedelta(days=4)).isoformat())

    def test_cancel_rolls_back_log_if_plant_update_fails(self):
        log = mark_watered(self.plant, self.student)
        with patch.object(Plant, "save", side_effect=RuntimeError("Ошибка")):
            with self.assertRaises(RuntimeError):
                self.cancel(log)
        log.refresh_from_db()
        self.plant.refresh_from_db()
        self.assertIsNone(log.cancelled_at)
        self.assertEqual(self.plant.last_watering_at, log.watered_at)

    def test_blank_reason_repeat_and_outdated_log_are_rejected(self):
        previous = WateringLog.objects.create(
            plant=self.plant, watered_by=self.student,
            watered_at=timezone.now() - timedelta(days=5),
        )
        latest = mark_watered(self.plant, self.student)
        self.assertEqual(self.cancel(latest, "  ").status_code, 400)
        self.assertEqual(self.cancel(previous).status_code, 400)
        latest.refresh_from_db()
        self.assertIsNone(latest.cancelled_at)
        self.assertEqual(self.cancel(latest).status_code, 200)
        self.assertEqual(self.cancel(latest).status_code, 400)

    def test_only_teacher_of_school_can_cancel(self):
        log = mark_watered(self.plant, self.student)
        self.client.force_authenticate(self.student)
        self.assertEqual(self.cancel(log).status_code, 404)
        foreign = User.objects.create_user(
            username="T0102", role=User.Role.TEACHER, approved_at=timezone.now(),
        )
        foreign_profile = TeacherProfile.objects.create(user=foreign)
        SchoolMembership.objects.create(
            teacher=foreign_profile, school=School.objects.create(name="Другая")
        )
        self.client.force_authenticate(foreign)
        self.assertEqual(self.cancel(log).status_code, 404)
        log.refresh_from_db()
        self.assertIsNone(log.cancelled_at)

    def test_current_interval_and_weather_history_after_cancel(self):
        schedule = WateringSchedule.objects.create(
            plant=self.plant, owner=self.teacher, interval_days=3,
            next_watering_date=timezone.localdate() + timedelta(days=3),
        )
        previous_at = timezone.now() - timedelta(days=10)
        WateringLog.objects.create(
            plant=self.plant, schedule=schedule, watered_by=self.teacher, watered_at=previous_at,
        )
        log = mark_watered(self.plant, self.teacher)
        schedule.interval_days = 7
        schedule.next_watering_date = timezone.localdate() + timedelta(days=7)
        schedule.save(update_fields=["interval_days", "next_watering_date"])
        adjustment = WateringScheduleAdjustment.objects.create(
            schedule=schedule, reason=WateringScheduleAdjustment.Reason.HEAT_WAVE,
            target_date=schedule.next_watering_date,
            resulting_date=schedule.next_watering_date - timedelta(days=2),
            adjustment_days=-2, applied_at=timezone.now(),
        )
        response = self.cancel(log)
        self.assertEqual(response.status_code, 200, response.data)
        schedule.refresh_from_db()
        adjustment.refresh_from_db()
        self.assertEqual(schedule.interval_days, 7)
        self.assertEqual(
            schedule.next_watering_date, timezone.localdate(previous_at) + timedelta(days=7)
        )
        self.assertIsNotNone(adjustment.reverted_at)
