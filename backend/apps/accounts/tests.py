import re
import uuid
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from .models import (
    ClassMembership,
    School,
    SchoolClass,
    SchoolMembership,
    StudentProfile,
    TeacherProfile,
    User,
)

PASSWORD = "strong-pass-123"


def make_admin(code="A0001"):
    return User.objects.create_user(username=code, password=PASSWORD, role=User.Role.ADMIN)


def make_teacher(code, school=None, password=PASSWORD, **fields):
    """Учитель с профилем и (опционально) закреплением за школой."""
    user = User.objects.create_user(
        username=code, password=password, role=User.Role.TEACHER, **fields
    )
    profile = TeacherProfile.objects.create(user=user)
    if school is not None:
        SchoolMembership.objects.create(teacher=profile, school=school)
    return user


def approve(user, moderator):
    user.approve(moderator)
    user.refresh_from_db()


class CreateDemoDataTests(TestCase):
    def test_creates_accounts_and_is_idempotent(self):
        """Seed создаёт демо-аккаунты (включая заявку T0002) и не падает на повторе."""
        call_command("create_demo_data")
        call_command("create_demo_data")

        admin = User.objects.get(username="A0001")
        self.assertEqual(admin.role, User.Role.ADMIN)
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(self.client.login(username="A0001", password="demo1234"))
        self.assertEqual(self.client.get("/admin/").status_code, status.HTTP_200_OK)
        teacher = User.objects.get(username="T0001")
        self.assertTrue(teacher.is_approved)
        pending = User.objects.get(username="T0002")
        self.assertEqual(pending.moderation_status, User.ModerationStatus.PENDING)
        # Идемпотентность: по одному экземпляру каждого демо-аккаунта
        for code in ("A0001", "T0001", "T0002", "S0001"):
            self.assertEqual(User.objects.filter(username=code).count(), 1, code)

    def test_existing_demo_admin_is_promoted_to_staff_superuser(self):
        """Повторный seed чинит A0001, созданного раньше без прав админ-панели."""
        User.objects.create_user(
            username="A0001", password="demo1234", role=User.Role.ADMIN,
        )
        call_command("create_demo_data")

        admin = User.objects.get(username="A0001")
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)


class UserModelTests(TestCase):
    def test_username_generation_by_category(self):
        """Генератор выдаёт A/T/S + 4 цифры и идёт по порядку внутри категории."""
        self.assertEqual(User.generate_username(User.Role.ADMIN), "A0001")
        self.assertEqual(User.generate_username(User.Role.TEACHER), "T0001")
        self.assertEqual(User.generate_username(User.Role.STUDENT), "S0001")

        student = User.objects.create_user(username="S0001", password=PASSWORD)
        self.assertEqual(student.username, "S0001")
        self.assertEqual(User.generate_username(User.Role.STUDENT), "S0002")

        with self.assertRaises(ValueError):
            User.generate_username("unknown-role")

    def test_username_format_constraint(self):
        """username обязан соответствовать схеме «буква категории + 4 цифры» (БД)."""
        with transaction.atomic():
            with self.assertRaises(IntegrityError):
                User.objects.create_user(username="tester", password=PASSWORD)

    def test_teacher_lifecycle_flags(self):
        """Регистрация -> утверждён модератором (админ); решение записано."""
        admin = make_admin()
        teacher = make_teacher(
            "T0001", email="teacher@school.local", first_name="Иван", last_name="Иванов"
        )
        self.assertFalse(teacher.is_approved)
        self.assertEqual(teacher.moderation_status, User.ModerationStatus.PENDING)

        approve(teacher, admin)
        self.assertTrue(teacher.is_approved)
        self.assertEqual(teacher.approved_by, admin)
        self.assertEqual(teacher.moderation_status, User.ModerationStatus.APPROVED)

    def test_reject_records_reason_and_approve_clears_it(self):
        """Отклонение сохраняет решение и причину; пересмотр снимает запись об отклонении."""
        admin = make_admin()
        teacher = make_teacher("T0001")

        teacher.reject(admin, "  Неизвестный мне человек ")
        teacher.refresh_from_db()
        self.assertEqual(teacher.moderation_status, User.ModerationStatus.REJECTED)
        self.assertEqual(teacher.rejection_reason, "Неизвестный мне человек")
        self.assertEqual(teacher.rejected_by, admin)

        approve(teacher, admin)
        self.assertEqual(teacher.moderation_status, User.ModerationStatus.APPROVED)
        self.assertEqual(teacher.moderation_status, User.ModerationStatus.APPROVED)
        self.assertIsNone(teacher.rejected_at)
        self.assertEqual(teacher.rejection_reason, "")

    def test_reject_approved_teacher_forbidden(self):
        """Утверждённого отклонить нельзя — для отзыва доступа служит архив."""
        admin = make_admin()
        teacher = make_teacher("T0001")
        approve(teacher, admin)
        with self.assertRaises(ValidationError):
            teacher.reject(admin, "поздно")
        self.assertTrue(teacher.is_approved)

    def test_moderation_decision_exclusive_constraint(self):
        """БД: утверждён и отклонён одновременно быть не может."""
        admin = make_admin()
        teacher = make_teacher("T0001")
        approve(teacher, admin)
        with transaction.atomic():
            with self.assertRaises(IntegrityError):
                User.objects.filter(pk=teacher.pk).update(rejected_at=timezone.now())

    def test_approval_by_responsible_teacher_of_same_school(self):
        """Утвердить учителя может утверждённый ответственный учитель его школы."""
        admin = make_admin()
        school = School.objects.create(name="Школа №1")
        responsible = make_teacher("T0001", school=school)
        approve(responsible, admin)
        School.objects.filter(pk=school.pk).update(responsible_teacher=responsible.teacher_profile)

        newcomer = make_teacher("T0002", school=school)
        approve(newcomer, responsible)
        self.assertTrue(newcomer.is_approved)
        self.assertEqual(newcomer.approved_by, responsible)

    def test_approval_by_responsible_teacher_of_other_school_rejected(self):
        """Ответственный учитель другой школы подтверждать не может."""
        admin = make_admin()
        school_a = School.objects.create(name="Школа №1")
        school_b = School.objects.create(name="Школа №2")
        responsible = make_teacher("T0001", school=school_a)
        approve(responsible, admin)
        School.objects.filter(pk=school_a.pk).update(responsible_teacher=responsible.teacher_profile)

        newcomer = make_teacher("T0002", school=school_b)
        with self.assertRaises(ValidationError):
            newcomer.approve(responsible)
        self.assertFalse(newcomer.is_approved)

    def test_unapproved_responsible_teacher_cannot_moderate(self):
        """Ответственный без собственного утверждения подтверждать не может."""
        make_admin()
        school = School.objects.create(name="Школа №1")
        responsible = make_teacher("T0001", school=school)
        School.objects.filter(pk=school.pk).update(responsible_teacher=responsible.teacher_profile)

        newcomer = make_teacher("T0002", school=school)
        with self.assertRaises(ValidationError):
            newcomer.approve(responsible)
        self.assertFalse(newcomer.is_approved)

    def test_approval_by_plain_teacher_rejected(self):
        """Обычный учитель (не ответственный) подтверждать не может."""
        make_admin()
        school = School.objects.create(name="Школа №1")
        plain_teacher = make_teacher("T0001", school=school)

        newcomer = make_teacher("T0002", school=school)
        with self.assertRaises(ValidationError):
            newcomer.approve(plain_teacher)
        self.assertFalse(newcomer.is_approved)

    def test_cannot_self_approve(self):
        """Никто не может изменить статус собственной учётной записи."""
        school = School.objects.create(name="Школа №1")
        responsible = make_teacher("T0001", school=school)
        School.objects.filter(pk=school.pk).update(responsible_teacher=responsible.teacher_profile)

        with self.assertRaises(ValidationError):
            responsible.approve(responsible)
        self.assertFalse(responsible.is_approved)
        with self.assertRaises(ValidationError):
            responsible.reject(responsible, "себя")

    def test_user_archive_and_restore(self):
        """Архив учётной записи вместо удаления: архив отключает вход, восстановление возвращает."""
        user = User.objects.create_user(username="S0009", password=PASSWORD)

        user.archive()
        user.refresh_from_db()
        self.assertTrue(user.is_archived)
        self.assertFalse(user.is_active)

        user.restore()
        user.refresh_from_db()
        self.assertFalse(user.is_archived)
        self.assertTrue(user.is_active)

    def test_uuid_entity_archive_and_restore(self):
        """Сущности на BaseModel архивируются, а не удаляются."""
        school = School.objects.create(name="Школа №1")
        self.assertFalse(school.is_archived)

        school.archive()
        school.refresh_from_db()
        self.assertTrue(school.is_archived)

        school.restore()
        school.refresh_from_db()
        self.assertFalse(school.is_archived)

    def test_school_responsible_teacher_must_be_attached_and_approved(self):
        """Ответственный школы должен быть закреплён за ней и утверждён (clean)."""
        admin = make_admin()
        school = School.objects.create(name="Школа №1")
        other_school = School.objects.create(name="Школа №2")
        teacher = make_teacher("T0001", school=other_school)
        approve(teacher, admin)

        # Учитель закреплён, но за другой школой
        school.responsible_teacher = teacher.teacher_profile
        with self.assertRaises(ValidationError):
            school.full_clean()

        # Закрепляем за этой школой — теперь валидно
        SchoolMembership.objects.create(teacher=teacher.teacher_profile, school=school)
        school = School.objects.get(pk=school.pk)
        school.responsible_teacher = TeacherProfile.objects.get(pk=teacher.teacher_profile.pk)
        school.full_clean()

        # Не утверждённый учитель ответственным быть не может
        pending = make_teacher("T0002", school=school)
        school.responsible_teacher = pending.teacher_profile
        with self.assertRaises(ValidationError):
            school.full_clean()

    def test_responsible_teacher_can_lead_several_schools(self):
        """Один учитель может быть ответственным в нескольких школах."""
        admin = make_admin()
        teacher = make_teacher("T0001")
        approve(teacher, admin)
        school1 = School.objects.create(
            name="Школа №1", responsible_teacher=teacher.teacher_profile
        )
        school2 = School.objects.create(
            name="Школа №2", responsible_teacher=teacher.teacher_profile
        )
        self.assertEqual(
            {school1.responsible_teacher_id, school2.responsible_teacher_id},
            {teacher.teacher_profile.pk},
        )

    def test_memberships_unique(self):
        """Закрепление (учитель, школа) и привязка (ученик, класс) уникальны."""
        school = School.objects.create(name="Школа №1")
        teacher = make_teacher("T0001", school=school)
        with transaction.atomic():
            with self.assertRaises(IntegrityError):
                SchoolMembership.objects.create(teacher=teacher.teacher_profile, school=school)

        student = User.objects.create_user(username="S0001", password=PASSWORD)
        student_profile = StudentProfile.objects.create(user=student)
        school_class = SchoolClass.objects.create(school=school, name="7А")
        ClassMembership.objects.create(student=student_profile, school_class=school_class)
        with transaction.atomic():
            with self.assertRaises(IntegrityError):
                ClassMembership.objects.create(student=student_profile, school_class=school_class)

    def test_class_name_unique_only_among_active(self):
        """Имя класса уникально среди действующих; имя архивного можно использовать снова."""
        school = School.objects.create(name="Школа №1")
        SchoolClass.objects.create(school=school, name="7А")
        SchoolClass.objects.create(school=school, name="7Б").archive()
        with transaction.atomic():
            with self.assertRaises(IntegrityError):
                SchoolClass.objects.create(school=school, name="7А")
        reused = SchoolClass.objects.create(school=school, name="7Б")
        self.assertFalse(reused.is_archived)

    def test_class_teacher_must_be_attached_and_approved(self):
        """Учителем класса может стать утверждённый учитель, закреплённый за школой (clean)."""
        admin = make_admin()
        school = School.objects.create(name="Школа №1")
        other_school = School.objects.create(name="Школа №2")
        outsider = make_teacher("T0001", school=other_school)
        approve(outsider, admin)
        pending = make_teacher("T0002", school=school)

        school_class = SchoolClass(school=school, name="7А", teacher=outsider)
        with self.assertRaises(ValidationError):
            school_class.full_clean()

        school_class.teacher = pending
        with self.assertRaises(ValidationError):
            school_class.full_clean()

        insider = make_teacher("T0003", school=school)
        approve(insider, admin)
        SchoolClass(school=school, name="7А", teacher=insider).full_clean()


class TeacherRegistrationApiTests(APITestCase):
    """Сценарий: учитель оставляет заявку — учётная запись «на согласовании»."""

    def setUp(self):
        self.school = School.objects.create(name="Школа №1")

    def _payload(self, **overrides):
        data = {
            "email": "new@school.local",
            "first_name": "Новый",
            "last_name": "Учитель",
            "password": "надёжный-пароль-1",
            "school_id": str(self.school.pk),
        }
        data.update(overrides)
        return data

    def test_school_directory_is_public(self):
        response = self.client.get(reverse("school_directory"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, [{"id": str(self.school.pk), "name": "Школа №1"}])

    def test_school_directory_ignores_expired_jwt(self):
        """Просроченный токен из фронтового интерцептора не ломает публичный список школ."""
        token = AccessToken.for_user(make_admin())
        token.set_exp(lifetime=timedelta(seconds=-1))
        response = self.client.get(
            reverse("school_directory"), HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, [{"id": str(self.school.pk), "name": "Школа №1"}])

    def test_registration_creates_pending_teacher(self):
        response = self.client.post(reverse("teacher_registration"), self._payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        teacher = User.objects.get(username=response.data["username"])
        self.assertTrue(re.fullmatch(r"T\d{4}", teacher.username))
        self.assertEqual(teacher.moderation_status, User.ModerationStatus.PENDING)
        self.assertEqual(teacher.teacher_profile.school_memberships.get().school, self.school)

        # Вход закрыт до утверждения
        login = self.client.post(
            reverse("token_obtain_pair"),
            {"username": teacher.username, "password": "надёжный-пароль-1"},
            format="json",
        )
        self.assertEqual(login.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn("не утверждена", login.data["detail"])

    def test_registration_duplicate_email_rejected(self):
        make_teacher("T0001", email="new@school.local")
        response = self.client.post(reverse("teacher_registration"), self._payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("email", response.data)

    def test_registration_weak_password_rejected(self):
        response = self.client.post(
            reverse("teacher_registration"), self._payload(password="12345678"), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", response.data)
        self.assertFalse(User.objects.filter(role=User.Role.TEACHER).exists())

    def test_registration_unknown_school_rejected(self):
        response = self.client.post(
            reverse("teacher_registration"),
            self._payload(school_id=str(uuid.uuid4())),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("school_id", response.data)


class TeacherModerationApiTests(APITestCase):
    """Раздел «Преподаватели»: список, карточка, решения модерации (SC-01)."""

    def setUp(self):
        self.admin = make_admin()
        self.school1 = School.objects.create(name="Школа №1")
        self.school2 = School.objects.create(name="Школа №2")
        self.responsible = make_teacher(
            "T0001", school=self.school1, first_name="Демо", last_name="Учитель"
        )
        approve(self.responsible, self.admin)
        School.objects.filter(pk=self.school1.pk).update(
            responsible_teacher=self.responsible.teacher_profile
        )
        self.candidate = make_teacher(
            "T0002", school=self.school1, first_name="Новый", last_name="Учитель"
        )
        self.plain = make_teacher("T0003", school=self.school1, email="plain@school.local")
        approve(self.plain, self.admin)
        self.outsider = make_teacher("T0004", school=self.school2)
        self.student = User.objects.create_user(username="S0001", password=PASSWORD)

    def _auth(self, user, password=PASSWORD):
        response = self.client.post(
            reverse("token_obtain_pair"), {"username": user.username, "password": password},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return {"HTTP_AUTHORIZATION": f"Bearer {response.data['access']}"}

    def test_admin_sees_all_teachers(self):
        response = self.client.get(reverse("teachers"), **self._auth(self.admin))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        by_code = {item["username"]: item for item in response.data}
        self.assertEqual(
            by_code["T0001"]["moderation_status"], User.ModerationStatus.APPROVED
        )
        self.assertEqual(
            by_code["T0002"]["moderation_status"], User.ModerationStatus.PENDING
        )
        self.assertTrue(by_code["T0004"]["can_moderate"])

    def test_responsible_sees_only_own_school_teachers(self):
        response = self.client.get(reverse("teachers"), **self._auth(self.responsible))
        usernames = {item["username"] for item in response.data}
        self.assertIn("T0002", usernames)
        self.assertNotIn("T0004", usernames)

    def test_responsible_scope_all_for_attaching(self):
        response = self.client.get(
            reverse("teachers") + "?scope=all", **self._auth(self.responsible)
        )
        usernames = {item["username"] for item in response.data}
        self.assertIn("T0004", usernames)

    def test_plain_teacher_and_student_forbidden(self):
        for user in (self.plain, self.student):
            response = self.client.get(reverse("teachers"), **self._auth(user))
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, user)

    def test_status_and_search_filters(self):
        response = self.client.get(
            reverse("teachers") + "?status=pending", **self._auth(self.admin)
        )
        self.assertEqual([item["username"] for item in response.data], ["T0002", "T0004"])
        response = self.client.get(
            reverse("teachers") + "?search=plain@school", **self._auth(self.admin)
        )
        self.assertEqual([item["username"] for item in response.data], ["T0003"])

    def test_admin_approves_candidate(self):
        response = self.client.post(
            reverse("teacher_approve", args=[self.candidate.pk]), **self._auth(self.admin)
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["moderation_status"], User.ModerationStatus.APPROVED
        )
        self.candidate.refresh_from_db()
        self.assertEqual(self.candidate.approved_by, self.admin)

    def test_responsible_approves_candidate_of_own_school(self):
        response = self.client.post(
            reverse("teacher_approve", args=[self.candidate.pk]), **self._auth(self.responsible)
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.candidate.refresh_from_db()
        self.assertEqual(self.candidate.approved_by, self.responsible)

    def test_responsible_cannot_moderate_other_school_candidate(self):
        response = self.client.post(
            reverse("teacher_approve", args=[self.outsider.pk]), **self._auth(self.responsible)
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        response = self.client.post(
            reverse("teacher_reject", args=[self.outsider.pk]), {}, **self._auth(self.responsible)
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_plain_teacher_cannot_moderate(self):
        response = self.client.post(
            reverse("teacher_approve", args=[self.candidate.pk]), **self._auth(self.plain)
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_self_moderation_forbidden(self):
        response = self.client.post(
            reverse("teacher_approve", args=[self.responsible.pk]), **self._auth(self.responsible)
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_double_decision_rejected(self):
        approve(self.candidate, self.admin)
        response = self.client.post(
            reverse("teacher_approve", args=[self.candidate.pk]), **self._auth(self.admin)
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["detail"], "Решение уже принято.")

    def test_reject_with_reason_and_review(self):
        response = self.client.post(
            reverse("teacher_reject", args=[self.candidate.pk]),
            {"reason": "Неизвестный мне человек"},
            **self._auth(self.responsible),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["moderation_status"], User.ModerationStatus.REJECTED)
        self.assertEqual(response.data["decision"]["reason"], "Неизвестный мне человек")
        self.candidate.refresh_from_db()
        self.assertEqual(self.candidate.rejected_by, self.responsible)

        # Вход отклонённому закрыт
        login = self.client.post(
            reverse("token_obtain_pair"),
            {"username": self.candidate.username, "password": PASSWORD},
            format="json",
        )
        self.assertEqual(login.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn("отклонена", login.data["detail"])

        # Пересмотр: отклонённого можно утвердить
        response = self.client.post(
            reverse("teacher_approve", args=[self.candidate.pk]), **self._auth(self.admin)
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.candidate.refresh_from_db()
        self.assertIsNone(self.candidate.rejected_at)

    def test_reject_approved_forbidden(self):
        approve(self.candidate, self.admin)
        response = self.client.post(
            reverse("teacher_reject", args=[self.candidate.pk]), {}, **self._auth(self.admin)
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIsInstance(response.data["detail"], str)
        self.assertIn("уже утверждена", response.data["detail"])

    def test_teacher_detail_card(self):
        response = self.client.get(
            reverse("teacher_detail", args=[self.candidate.pk]), **self._auth(self.admin)
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["email"], self.candidate.email)
        self.assertEqual(
            response.data["schools"], [{"id": str(self.school1.pk), "name": "Школа №1"}]
        )
        self.assertFalse(response.data["email_verified"])

    def test_unknown_teacher_404(self):
        response = self.client.get(
            reverse("teacher_detail", args=[self.student.pk]), **self._auth(self.admin)
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class SchoolsApiTests(APITestCase):
    """Раздел «Школы»: список, карточка, закрепление учителей (SC-02, SC-03)."""

    def setUp(self):
        self.admin = make_admin()
        self.school1 = School.objects.create(name="Школа №1")
        self.school2 = School.objects.create(name="Школа №2")
        self.responsible = make_teacher("T0001", school=self.school1)
        approve(self.responsible, self.admin)
        School.objects.filter(pk=self.school1.pk).update(
            responsible_teacher=self.responsible.teacher_profile
        )
        self.plain = make_teacher(
            "T0002", school=self.school1, first_name="Пётр", last_name="Петров"
        )
        approve(self.plain, self.admin)
        self.class_7a = SchoolClass.objects.create(
            school=self.school1, name="7А", teacher=self.plain
        )
        self.outsider = make_teacher("T0003", school=self.school2)
        approve(self.outsider, self.admin)
        self.student = User.objects.create_user(username="S0001", password=PASSWORD)

    def _auth(self, user, password=PASSWORD):
        response = self.client.post(
            reverse("token_obtain_pair"), {"username": user.username, "password": password},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return {"HTTP_AUTHORIZATION": f"Bearer {response.data['access']}"}

    def test_admin_sees_all_teacher_sees_own(self):
        response = self.client.get(reverse("schools"), **self._auth(self.admin))
        self.assertEqual([s["name"] for s in response.data], ["Школа №1", "Школа №2"])
        response = self.client.get(reverse("schools"), **self._auth(self.plain))
        self.assertEqual([s["name"] for s in response.data], ["Школа №1"])
        item = response.data[0]
        self.assertFalse(item["can_edit"])
        self.assertEqual(item["teachers_count"], 2)
        self.assertEqual(item["classes_count"], 1)

    def test_student_forbidden(self):
        response = self.client.get(reverse("schools"), **self._auth(self.student))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_create_school_admin_only(self):
        response = self.client.post(
            reverse("schools"), {"name": "Школа №3"}, **self._auth(self.admin)
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        response = self.client.post(
            reverse("schools"), {"name": "Школа №4"}, **self._auth(self.responsible)
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_create_school_duplicate_name(self):
        response = self.client.post(
            reverse("schools"), {"name": "Школа №1"}, **self._auth(self.admin)
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("name", response.data)

    def test_school_detail_access(self):
        response = self.client.get(
            reverse("school_detail", args=[self.school1.pk]), **self._auth(self.plain)
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response = self.client.get(
            reverse("school_detail", args=[self.school1.pk]), **self._auth(self.outsider)
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        response = self.client.get(
            reverse("school_detail", args=[self.school1.pk]), **self._auth(self.student)
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_plain_member_sees_only_own_classes_readonly(self):
        response = self.client.get(
            reverse("school_detail", args=[self.school1.pk]), **self._auth(self.plain)
        )
        data = response.data
        self.assertFalse(data["can_edit"])
        self.assertEqual([c["name"] for c in data["classes"]], ["7А"])
        self.assertTrue(data["classes"][0]["can_invite"])  # свой класс
        self.assertTrue(data["teachers"])  # список учителей виден (только чтение)
        # name учителя — строка ФИО для отображения, не объект
        teachers = {t["username"]: t["name"] for t in data["teachers"]}
        self.assertEqual(teachers["T0002"], "Петров Пётр")
        self.assertTrue(
            all(n is None or isinstance(n, str) for n in teachers.values())
        )

    def test_responsible_sees_all_classes_and_can_edit(self):
        SchoolClass.objects.create(school=self.school1, name="7Б", teacher=self.responsible)
        response = self.client.get(
            reverse("school_detail", args=[self.school1.pk]), **self._auth(self.responsible)
        )
        data = response.data
        self.assertTrue(data["can_edit"])
        self.assertEqual([c["name"] for c in data["classes"]], ["7А", "7Б"])

    def test_patch_name(self):
        response = self.client.patch(
            reverse("school_detail", args=[self.school1.pk]),
            {"name": "Школа №1 (обновлённая)"},
            format="json",
            **self._auth(self.responsible),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.school1.refresh_from_db()
        self.assertEqual(self.school1.name, "Школа №1 (обновлённая)")

    def test_patch_name_by_plain_member_forbidden(self):
        response = self.client.patch(
            reverse("school_detail", args=[self.school1.pk]),
            {"name": "Новое"},
            format="json",
            **self._auth(self.plain),
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_patch_responsible_admin_only(self):
        response = self.client.patch(
            reverse("school_detail", args=[self.school1.pk]),
            {"responsible_teacher_id": self.plain.pk},
            format="json",
            **self._auth(self.responsible),
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        response = self.client.patch(
            reverse("school_detail", args=[self.school1.pk]),
            {"responsible_teacher_id": self.plain.pk},
            format="json",
            **self._auth(self.admin),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.school1.refresh_from_db()
        self.assertEqual(self.school1.responsible_teacher.user, self.plain)

    def test_patch_responsible_must_be_attached_and_approved(self):
        pending = make_teacher("T0009", school=self.school1)
        response = self.client.patch(
            reverse("school_detail", args=[self.school1.pk]),
            {"responsible_teacher_id": self.outsider.pk},
            format="json",
            **self._auth(self.admin),
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        response = self.client.patch(
            reverse("school_detail", args=[self.school1.pk]),
            {"responsible_teacher_id": pending.pk},
            format="json",
            **self._auth(self.admin),
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("responsible_teacher_id", response.data)

    def test_attach_and_detach_flow(self):
        url = reverse("school_teacher", args=[self.school1.pk, self.outsider.pk])
        response = self.client.post(url, **self._auth(self.admin))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        membership = SchoolMembership.objects.get(
            teacher=self.outsider.teacher_profile, school=self.school1
        )
        self.assertFalse(membership.is_archived)

        # Повторное закрепление запрещено
        response = self.client.post(url, **self._auth(self.admin))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        # Открепление — архив записи
        response = self.client.delete(url, **self._auth(self.admin))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        membership.refresh_from_db()
        self.assertTrue(membership.is_archived)

        # Повторное закрепление восстанавливает архивную запись
        response = self.client.post(url, **self._auth(self.admin))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            SchoolMembership.objects.filter(
                teacher=self.outsider.teacher_profile, school=self.school1
            ).count(),
            1,
        )

    def test_attach_by_responsible(self):
        response = self.client.post(
            reverse("school_teacher", args=[self.school1.pk, self.outsider.pk]),
            **self._auth(self.responsible),
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_detach_responsible_of_school_forbidden(self):
        url = reverse("school_teacher", args=[self.school1.pk, self.responsible.pk])
        response = self.client.delete(url, **self._auth(self.admin))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("ответственного", response.data["detail"])

    def test_detach_class_teacher_forbidden(self):
        url = reverse("school_teacher", args=[self.school1.pk, self.plain.pk])
        response = self.client.delete(url, **self._auth(self.admin))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("классы", response.data["detail"])

        # После снятия с класса открепление проходит
        SchoolClass.objects.filter(pk=self.class_7a.pk).update(teacher=None)
        response = self.client.delete(url, **self._auth(self.admin))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_detach_not_attached_404(self):
        url = reverse("school_teacher", args=[self.school1.pk, self.outsider.pk])
        response = self.client.delete(url, **self._auth(self.admin))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class ClassesApiTests(APITestCase):
    """Классы/группы в карточке школы: создание, изменение, архив (SC-03)."""

    def setUp(self):
        self.admin = make_admin()
        self.school = School.objects.create(name="Школа №1")
        self.responsible = make_teacher("T0001", school=self.school)
        approve(self.responsible, self.admin)
        School.objects.filter(pk=self.school.pk).update(
            responsible_teacher=self.responsible.teacher_profile
        )
        self.plain = make_teacher("T0002", school=self.school)
        approve(self.plain, self.admin)
        self.outsider = make_teacher("T0003", school=School.objects.create(name="Школа №2"))
        approve(self.outsider, self.admin)
        self.pending = make_teacher("T0004", school=self.school)

    def _auth(self, user, password=PASSWORD):
        response = self.client.post(
            reverse("token_obtain_pair"), {"username": user.username, "password": password},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return {"HTTP_AUTHORIZATION": f"Bearer {response.data['access']}"}

    def test_create_class(self):
        response = self.client.post(
            reverse("school_classes", args=[self.school.pk]),
            {"name": "5А"},
            **self._auth(self.responsible),
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        response = self.client.post(
            reverse("school_classes", args=[self.school.pk]),
            {"name": "5Б", "teacher_id": self.plain.pk},
            **self._auth(self.admin),
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["teacher"]["user_id"], self.plain.pk)

    def test_create_class_duplicate_name(self):
        SchoolClass.objects.create(school=self.school, name="5А")
        response = self.client.post(
            reverse("school_classes", args=[self.school.pk]),
            {"name": "5А"},
            **self._auth(self.responsible),
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("name", response.data)

    def test_create_class_archived_name_reuse(self):
        SchoolClass.objects.create(school=self.school, name="5А").archive()
        response = self.client.post(
            reverse("school_classes", args=[self.school.pk]),
            {"name": "5А"},
            **self._auth(self.responsible),
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_create_class_teacher_validation(self):
        url = reverse("school_classes", args=[self.school.pk])
        cases = [
            ({"name": "5В", "teacher_id": self.outsider.pk}, 400),  # не из школы
            ({"name": "5Г", "teacher_id": self.pending.pk}, 400),   # не утверждён
            ({"name": "5Д", "teacher_id": 10**9}, 400),             # не найден
        ]
        for payload, expected in cases:
            response = self.client.post(url, payload, **self._auth(self.responsible))
            self.assertEqual(response.status_code, expected, payload)
            if expected == 400:
                self.assertIn("teacher_id", response.data)

    def test_create_class_by_plain_member_forbidden(self):
        response = self.client.post(
            reverse("school_classes", args=[self.school.pk]),
            {"name": "5А"},
            **self._auth(self.plain),
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_patch_class(self):
        school_class = SchoolClass.objects.create(school=self.school, name="5А", teacher=self.plain)
        response = self.client.patch(
            reverse("class_detail", args=[school_class.pk]),
            {"name": "5А (группа)", "teacher_id": self.responsible.pk},
            format="json",
            **self._auth(self.responsible),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        school_class.refresh_from_db()
        self.assertEqual(school_class.name, "5А (группа)")
        self.assertEqual(school_class.teacher, self.responsible)

        # teacher_id=null снимает ответственного
        response = self.client.patch(
            reverse("class_detail", args=[school_class.pk]),
            {"teacher_id": None},
            format="json",
            **self._auth(self.admin),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        school_class.refresh_from_db()
        self.assertIsNone(school_class.teacher)

    def test_patch_class_duplicate_name(self):
        SchoolClass.objects.create(school=self.school, name="5А")
        other = SchoolClass.objects.create(school=self.school, name="5Б")
        response = self.client.patch(
            reverse("class_detail", args=[other.pk]),
            {"name": "5А"},
            format="json",
            **self._auth(self.admin),
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_patch_class_by_plain_member_forbidden(self):
        school_class = SchoolClass.objects.create(school=self.school, name="5А")
        response = self.client.patch(
            reverse("class_detail", args=[school_class.pk]),
            {"name": "5Б"},
            format="json",
            **self._auth(self.plain),
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_archive_class(self):
        school_class = SchoolClass.objects.create(school=self.school, name="5А")
        response = self.client.post(
            reverse("class_archive", args=[school_class.pk]), **self._auth(self.responsible)
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        school_class.refresh_from_db()
        self.assertTrue(school_class.is_archived)
        # Заархивированный класс больше не отдаётся публичной ссылкой
        response = self.client.get(
            reverse("student_registration_class", args=[school_class.invite_uuid])
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class StudentJoinApiTests(APITestCase):
    """Сценарий: авторизованный ученик подключается к классу по ссылке (SC-06)."""

    def setUp(self):
        self.school = School.objects.create(name="Школа №1")
        self.class_7a = SchoolClass.objects.create(school=self.school, name="7А")
        self.class_7b = SchoolClass.objects.create(school=self.school, name="7Б")
        self.student = User.objects.create_user(username="S0001", password=PASSWORD)
        self.student_profile = StudentProfile.objects.create(user=self.student)
        ClassMembership.objects.create(
            student=self.student_profile, school_class=self.class_7a
        )
        self.teacher = make_teacher("T0001", school=self.school)
        self.admin = make_admin()
        approve(self.teacher, self.admin)

    def _auth(self, user, password=PASSWORD):
        response = self.client.post(
            reverse("token_obtain_pair"), {"username": user.username, "password": password},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return {"HTTP_AUTHORIZATION": f"Bearer {response.data['access']}"}

    def _join(self, school_class, user=None):
        return self.client.post(
            reverse("student_join"),
            {"invite_uuid": str(school_class.invite_uuid)},
            **self._auth(user or self.student),
        )

    def test_join_new_class(self):
        response = self._join(self.class_7b)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "joined")
        self.assertTrue(
            ClassMembership.objects.filter(
                student=self.student_profile, school_class=self.class_7b,
                archived_at__isnull=True,
            ).exists()
        )

        # Повторное подключение — «уже подключены»
        response = self._join(self.class_7b)
        self.assertEqual(response.data["status"], "already")

    def test_join_restores_archived_membership(self):
        membership = ClassMembership.objects.get(
            student=self.student_profile, school_class=self.class_7a
        )
        membership.archive()
        response = self._join(self.class_7a)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "joined")
        membership.refresh_from_db()
        self.assertFalse(membership.is_archived)

    def test_join_creates_missing_profile(self):
        student = User.objects.create_user(username="S0002", password=PASSWORD)
        response = self._join(self.class_7b, user=student)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(StudentProfile.objects.filter(user=student).exists())

    def test_join_forbidden_for_teacher_and_admin(self):
        for user in (self.teacher, self.admin):
            response = self._join(self.class_7b, user=user)
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, user)
            self.assertEqual(response.data["detail"], "Ссылка предназначена для учеников.")

    def test_join_unknown_or_archived_class(self):
        response = self.client.post(
            reverse("student_join"),
            {"invite_uuid": str(uuid.uuid4())},
            **self._auth(self.student),
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.data["detail"], "Ссылка недействительна.")

        self.class_7b.archive()
        response = self._join(self.class_7b)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_join_requires_authentication(self):
        response = self.client.post(
            reverse("student_join"), {"invite_uuid": str(self.class_7b.invite_uuid)}
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class StudentRegistrationApiTests(APITestCase):
    """Сценарий: учитель получает ссылку класса, ученик по ней создаёт учётную запись."""

    def setUp(self):
        self.admin = make_admin()
        self.school = School.objects.create(name="Школа №1")
        self.teacher = make_teacher("T0001", school=self.school)
        approve(self.teacher, self.admin)
        self.class_7a = SchoolClass.objects.create(
            school=self.school, name="7А", teacher=self.teacher
        )
        self.class_7b = SchoolClass.objects.create(school=self.school, name="7Б")

    def _auth(self):
        response = self.client.post(
            reverse("token_obtain_pair"),
            {"username": "T0001", "password": PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return {"HTTP_AUTHORIZATION": f"Bearer {response.data['access']}"}

    def test_teacher_classes_own_only(self):
        """Обычный учитель видит только свои классы, чужих школы — нет."""
        response = self.client.get(reverse("teacher_classes"), **self._auth())
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [(c["name"], c["school_name"]) for c in response.data], [("7А", "Школа №1")]
        )

    def test_teacher_classes_school_responsible_sees_all(self):
        """Ответственный за школу видит все классы школы, но не чужой школы."""
        School.objects.filter(pk=self.school.pk).update(
            responsible_teacher=self.teacher.teacher_profile
        )
        other_school = School.objects.create(name="Школа №2")
        other_teacher = make_teacher("T0002", school=other_school)
        SchoolClass.objects.create(school=other_school, name="5А", teacher=other_teacher)

        response = self.client.get(reverse("teacher_classes"), **self._auth())
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([c["name"] for c in response.data], ["7А", "7Б"])

    def test_teacher_classes_requires_approved_teacher(self):
        """Школьнику и учителю без утверждения endpoint недоступен."""
        student = User.objects.create_user(username="S0009", password=PASSWORD)
        access = self.client.post(
            reverse("token_obtain_pair"),
            {"username": "S0009", "password": PASSWORD},
            format="json",
        ).data["access"]
        response = self.client.get(
            reverse("teacher_classes"), HTTP_AUTHORIZATION=f"Bearer {access}"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(StudentProfile.objects.filter(user=student).exists())

        # Учитель «на согласовании» не может войти вовсе — вход закрыт на выдаче токена
        make_teacher("T0009", school=self.school)
        response = self.client.post(
            reverse("token_obtain_pair"),
            {"username": "T0009", "password": PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn("не утверждена", response.data["detail"])

    def test_student_registration_flow(self):
        """Ученик регистрируется по ссылке класса и входит по коду и паролю."""
        response = self.client.post(
            reverse("student_registration"),
            {"invite_uuid": str(self.class_7a.invite_uuid), "password": "ученик-пароль-1"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["username"], "S0001")
        self.assertEqual(response.data["class_name"], "7А")
        self.assertEqual(response.data["school_name"], "Школа №1")

        profile = StudentProfile.objects.get(user__username="S0001")
        membership = profile.class_memberships.get()
        self.assertEqual(membership.school_class, self.class_7a)

        # Вход по выданному коду
        login = self.client.post(
            reverse("token_obtain_pair"),
            {"username": "S0001", "password": "ученик-пароль-1"},
            format="json",
        )
        self.assertEqual(login.status_code, status.HTTP_200_OK)

    def test_student_registration_unknown_class_rejected(self):
        response = self.client.post(
            reverse("student_registration"),
            {"invite_uuid": str(uuid.uuid4()), "password": "ученик-пароль-1"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(User.objects.filter(role=User.Role.STUDENT).exists())

    def test_student_registration_archived_class_rejected(self):
        self.class_7a.archive()
        response = self.client.post(
            reverse("student_registration"),
            {"invite_uuid": str(self.class_7a.invite_uuid), "password": "ученик-пароль-1"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_student_registration_weak_password_rejected(self):
        """Пароль проверяется стандартными валидаторами Django (цифровой — слабый)."""
        response = self.client.post(
            reverse("student_registration"),
            {"invite_uuid": str(self.class_7a.invite_uuid), "password": "12345678"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", response.data)
        self.assertFalse(User.objects.filter(role=User.Role.STUDENT).exists())

    def test_student_registration_class_info_public(self):
        """Публичные данные класса из ссылки доступны без авторизации."""
        response = self.client.get(
            reverse("student_registration_class", args=[self.class_7a.invite_uuid])
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data,
            {
                "invite_uuid": str(self.class_7a.invite_uuid),
                "class_name": "7А",
                "school_name": "Школа №1",
            },
        )

        unknown = self.client.get(
            reverse("student_registration_class", args=["00000000-0000-0000-0000-000000000000"])
        )
        self.assertEqual(unknown.status_code, status.HTTP_404_NOT_FOUND)


class AuthApiTests(APITestCase):
    def setUp(self):
        self.admin = make_admin()
        self.user = User.objects.create_user(username="S0001", password=PASSWORD)

    def _get_access_token(self, identifier: str) -> str:
        response = self.client.post(
            reverse("token_obtain_pair"),
            {"username": identifier, "password": PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return response.data["access"]

    def _me_username(self, identifier: str) -> str:
        """Входит с identifier (username или email) и возвращает username профиля."""
        access = self._get_access_token(identifier)
        response = self.client.get(reverse("me"), HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return response.data["username"]

    def test_login_by_username_and_by_email(self):
        teacher = make_teacher(
            "T0001", email="teacher@school.local", first_name="Иван", last_name="Иванов"
        )
        approve(teacher, self.admin)
        # По username...
        self.assertEqual(self._me_username("T0001"), "T0001")
        # ...и по email (регистронезависимо).
        self.assertEqual(self._me_username("TEACHER@SCHOOL.LOCAL"), "T0001")

    def test_pending_teacher_login_blocked(self):
        pending = make_teacher("T0002", email="pending@school.local")
        response = self.client.post(
            reverse("token_obtain_pair"),
            {"username": "pending@school.local", "password": PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn("не утверждена", response.data["detail"])

        # После утверждения вход открывается
        approve(pending, self.admin)
        self.assertEqual(self._me_username("T0002"), "T0002")

    def test_rejected_teacher_login_blocked(self):
        rejected = make_teacher("T0003", email="rejected@school.local")
        rejected.reject(self.admin, "причина")
        response = self.client.post(
            reverse("token_obtain_pair"),
            {"username": "T0003", "password": PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn("отклонена", response.data["detail"])

    def test_token_obtain_and_me(self):
        access = self._get_access_token("S0001")
        response = self.client.get(reverse("me"), HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["username"], "S0001")
        self.assertEqual(response.data["role"], "student")

    def test_me_profile_for_student(self):
        """У школьника в /me/ приходят его классы/группы со школой и учителем."""
        school = School.objects.create(name="Школа №1")
        teacher = make_teacher(
            "T0001", school=school, first_name="Иван", last_name="Иванов"
        )
        school_class = SchoolClass.objects.create(school=school, name="7А", teacher=teacher)
        other_class = SchoolClass.objects.create(school=school, name="7Б")
        profile = StudentProfile.objects.create(user=self.user)
        ClassMembership.objects.create(student=profile, school_class=school_class)
        ClassMembership.objects.create(student=profile, school_class=other_class)

        access = self._get_access_token("S0001")
        response = self.client.get(reverse("me"), HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["role_display"], "Школьник")
        self.assertEqual(
            response.data["profile"],
            {
                "classes": [
                    {
                        "id": str(school_class.pk),
                        "invite_uuid": str(school_class.invite_uuid),
                        "name": "7А",
                        "school": {"id": str(school.pk), "name": "Школа №1"},
                        "teacher": {
                            "user_id": teacher.pk,
                            "username": "T0001",
                            "name": "Иванов Иван",
                        },
                    },
                    {
                        "id": str(other_class.pk),
                        "invite_uuid": str(other_class.invite_uuid),
                        "name": "7Б",
                        "school": {"id": str(school.pk), "name": "Школа №1"},
                        "teacher": None,
                    },
                ],
                "schools": [],
            },
        )

    def test_me_profile_for_teacher(self):
        """У учителя — его школы с признаком «ответственный»."""
        school1 = School.objects.create(name="Школа №1")
        school2 = School.objects.create(name="Школа №2")
        teacher = make_teacher("T0002", school=school1)
        approve(teacher, self.admin)
        second = make_teacher("T0003")
        SchoolMembership.objects.create(teacher=second.teacher_profile, school=school2)
        responsible = make_teacher("T0001", school=school1)
        approve(responsible, self.admin)
        School.objects.filter(pk=school1.pk).update(responsible_teacher=responsible.teacher_profile)

        access = self._get_access_token("T0002")
        response = self.client.get(reverse("me"), HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["role_display"], "Учитель")
        self.assertEqual(
            response.data["profile"],
            {
                "classes": [],
                "schools": [
                    {"id": str(school1.pk), "name": "Школа №1", "is_responsible": False},
                ],
            },
        )

        # Ответственный видит признак и у второй школы после закрепления
        SchoolMembership.objects.create(teacher=responsible.teacher_profile, school=school2)
        School.objects.filter(pk=school2.pk).update(responsible_teacher=responsible.teacher_profile)
        access = self._get_access_token("T0001")
        response = self.client.get(reverse("me"), HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(
            response.data["profile"]["schools"],
            [
                {"id": str(school1.pk), "name": "Школа №1", "is_responsible": True},
                {"id": str(school2.pk), "name": "Школа №2", "is_responsible": True},
            ],
        )

    def test_me_profile_without_bindings(self):
        """Без профиля (например, администратор) контекст пустой."""
        self.assertEqual(self._me_username("A0001"), "A0001")
        access = self._get_access_token("A0001")
        response = self.client.get(reverse("me"), HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(
            response.data["profile"],
            {"classes": [], "schools": []},
        )

    def test_me_requires_authentication(self):
        response = self.client.get(reverse("me"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_wrong_password_rejected(self):
        response = self.client.post(
            reverse("token_obtain_pair"),
            {"username": "S0001", "password": "wrong"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_archived_user_cannot_login(self):
        self.user.archive()
        response = self.client.post(
            reverse("token_obtain_pair"),
            {"username": "S0001", "password": PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_bot_link_code_and_exchange_flow(self):
        access = self._get_access_token("S0001")
        link = self.client.post(reverse("bot_link_code"), HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(link.status_code, status.HTTP_201_CREATED)
        code = link.data["code"]
        self.assertTrue(re.fullmatch(r"\d{6}", code))

        # Без сервисного токена обмен запрещён
        denied = self.client.post(reverse("bot_exchange"), {"code": code}, format="json")
        self.assertEqual(denied.status_code, status.HTTP_403_FORBIDDEN)

        # С сервисным токеном бот получает пользователя
        with self.settings(SERVICE_TOKEN="svc-token"):
            exchange = self.client.post(
                reverse("bot_exchange"),
                {"code": code},
                format="json",
                HTTP_X_SERVICE_TOKEN="svc-token",
            )
        self.assertEqual(exchange.status_code, status.HTTP_200_OK)
        self.assertEqual(exchange.data["username"], "S0001")

        # Код одноразовый
        with self.settings(SERVICE_TOKEN="svc-token"):
            reuse = self.client.post(
                reverse("bot_exchange"),
                {"code": code},
                format="json",
                HTTP_X_SERVICE_TOKEN="svc-token",
            )
        self.assertEqual(reuse.status_code, status.HTTP_400_BAD_REQUEST)
