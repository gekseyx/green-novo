import re

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import School, SchoolClass, StudentProfile, TeacherProfile, User


class UserModelTests(TestCase):
    def test_username_generation_by_category(self):
        """Генератор выдаёт A/T/S + 4 цифры и идёт по порядку внутри категории."""
        self.assertEqual(User.generate_username(User.Role.ADMIN), "A0001")
        self.assertEqual(User.generate_username(User.Role.TEACHER), "T0001")
        self.assertEqual(User.generate_username(User.Role.STUDENT), "S0001")

        student = User.objects.create_user(username="S0001", password="pass-12345")
        self.assertEqual(student.username, "S0001")
        self.assertEqual(User.generate_username(User.Role.STUDENT), "S0002")

        with self.assertRaises(ValueError):
            User.generate_username("unknown-role")

    def test_username_format_constraint(self):
        """username обязан соответствовать схеме «буква категории + 4 цифры» (БД)."""
        with transaction.atomic():
            with self.assertRaises(IntegrityError):
                User.objects.create_user(username="tester", password="pass-12345")

    def test_teacher_lifecycle_flags(self):
        """Регистрация -> email подтверждён -> подтверждён модератором (админ)."""
        admin = User.objects.create_user(
            username="A0001", password="pass-12345", role=User.Role.ADMIN
        )
        school = School.objects.create(name="Школа №1")
        teacher = User.objects.create_user(
            username="T0001",
            password="pass-12345",
            email="teacher@school.local",
            role=User.Role.TEACHER,
        )
        TeacherProfile.objects.create(user=teacher, school=school)
        self.assertFalse(teacher.is_email_verified)
        self.assertFalse(teacher.is_approved)

        teacher.mark_email_verified()
        teacher.approve(admin)
        teacher.refresh_from_db()
        self.assertTrue(teacher.is_email_verified)
        self.assertTrue(teacher.is_approved)
        self.assertEqual(teacher.approved_by, admin)

    def test_approval_by_responsible_teacher_of_same_school(self):
        """Верифицировать учителя может ответственный учитель его школы."""
        school = School.objects.create(name="Школа №1")
        responsible = User.objects.create_user(
            username="T0001", password="pass-12345", role=User.Role.TEACHER
        )
        responsible_profile = TeacherProfile.objects.create(user=responsible, school=school)
        school.responsible_teacher = responsible_profile
        school.save()

        newcomer = User.objects.create_user(
            username="T0002", password="pass-12345", role=User.Role.TEACHER
        )
        TeacherProfile.objects.create(user=newcomer, school=school)

        newcomer.approve(responsible)
        newcomer.refresh_from_db()
        self.assertTrue(newcomer.is_approved)
        self.assertEqual(newcomer.approved_by, responsible)

    def test_approval_by_responsible_teacher_of_other_school_rejected(self):
        """Ответственный учитель другой школы подтверждать не может."""
        school_a = School.objects.create(name="Школа №1")
        school_b = School.objects.create(name="Школа №2")
        responsible = User.objects.create_user(
            username="T0001", password="pass-12345", role=User.Role.TEACHER
        )
        responsible_profile = TeacherProfile.objects.create(user=responsible, school=school_a)
        School.objects.filter(pk=school_a.pk).update(responsible_teacher=responsible_profile)

        newcomer = User.objects.create_user(
            username="T0002", password="pass-12345", role=User.Role.TEACHER
        )
        TeacherProfile.objects.create(user=newcomer, school=school_b)

        with self.assertRaises(ValidationError):
            newcomer.approve(responsible)
        newcomer.refresh_from_db()
        self.assertFalse(newcomer.is_approved)

    def test_approval_by_plain_teacher_rejected(self):
        """Обычный учитель (не ответственный) подтверждать не может."""
        school = School.objects.create(name="Школа №1")
        plain_teacher = User.objects.create_user(
            username="T0001", password="pass-12345", role=User.Role.TEACHER
        )
        TeacherProfile.objects.create(user=plain_teacher, school=school)

        newcomer = User.objects.create_user(
            username="T0002", password="pass-12345", role=User.Role.TEACHER
        )
        TeacherProfile.objects.create(user=newcomer, school=school)

        with self.assertRaises(ValidationError):
            newcomer.approve(plain_teacher)
        self.assertFalse(newcomer.is_approved)

    def test_cannot_self_approve(self):
        """Ответственный учитель не может подтвердить собственную учётную запись."""
        school = School.objects.create(name="Школа №1")
        responsible = User.objects.create_user(
            username="T0001", password="pass-12345", role=User.Role.TEACHER
        )
        responsible_profile = TeacherProfile.objects.create(user=responsible, school=school)
        school.responsible_teacher = responsible_profile
        school.save()

        with self.assertRaises(ValidationError):
            responsible.approve(responsible)
        self.assertFalse(responsible.is_approved)

    def test_user_archive_and_restore(self):
        """Архив учётной записи вместо удаления: архив отключает вход, восстановление возвращает."""
        user = User.objects.create_user(username="S0009", password="pass-12345")

        user.archive()
        user.refresh_from_db()
        self.assertTrue(user.is_archived)
        self.assertFalse(user.is_active)

        user.restore()
        user.refresh_from_db()
        self.assertFalse(user.is_archived)
        self.assertTrue(user.is_active)

    def test_uuid_entity_archive_and_restore(self):
        """Сущности на UUIDModel архивируются, а не удаляются."""
        school = School.objects.create(name="Школа №1")
        self.assertFalse(school.is_archived)

        school.archive()
        school.refresh_from_db()
        self.assertTrue(school.is_archived)

        school.restore()
        school.refresh_from_db()
        self.assertFalse(school.is_archived)

    def test_school_responsible_teacher_must_belong_to_school(self):
        """Ответственный учитель школы должен работать в этой школе (clean)."""
        school = School.objects.create(name="Школа №1")
        other_school = School.objects.create(name="Школа №2")
        teacher = User.objects.create_user(
            username="T0001", password="pass-12345", role=User.Role.TEACHER
        )
        profile = TeacherProfile.objects.create(user=teacher, school=other_school)

        school.responsible_teacher = profile
        with self.assertRaises(ValidationError):
            school.full_clean()

        profile.school = school
        profile.save()

        # Свежие объекты без кэша связанных моделей
        school = School.objects.get(pk=school.pk)
        school.responsible_teacher = TeacherProfile.objects.get(pk=profile.pk)
        school.full_clean()  # теперь учитель из этой школы — валидно

    def test_responsible_teacher_link_is_one_to_one(self):
        """Профиль учителя может быть ответственным максимум за одну школу."""
        school1 = School.objects.create(name="Школа №1")
        school2 = School.objects.create(name="Школа №2")
        teacher = User.objects.create_user(
            username="T0001", password="pass-12345", role=User.Role.TEACHER
        )
        profile = TeacherProfile.objects.create(user=teacher, school=school1)

        school1.responsible_teacher = profile
        school1.save()

        school2.responsible_teacher = profile
        with transaction.atomic():
            with self.assertRaises(IntegrityError):
                school2.save()

    def test_student_profile_class_must_match_school(self):
        school_a = School.objects.create(name="Школа №1")
        school_b = School.objects.create(name="Школа №2")
        class_b = SchoolClass.objects.create(school=school_b, name="7А")

        student = User.objects.create_user(
            username="S0001", password="pass-12345", role=User.Role.STUDENT
        )
        profile = StudentProfile(user=student, school=school_a, school_class=class_b)
        with self.assertRaises(ValidationError):
            profile.full_clean()


class AuthApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="S0001", password="strong-pass-123")

    def _get_access_token(self, identifier: str) -> str:
        response = self.client.post(
            reverse("token_obtain_pair"),
            {"username": identifier, "password": "strong-pass-123"},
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
        User.objects.create_user(
            username="T0001",
            password="strong-pass-123",
            email="teacher@school.local",
            role=User.Role.TEACHER,
        )
        # По username...
        self.assertEqual(self._me_username("T0001"), "T0001")
        # ...и по email (регистронезависимо).
        self.assertEqual(self._me_username("TEACHER@SCHOOL.LOCAL"), "T0001")

    def test_token_obtain_and_me(self):
        access = self._get_access_token("S0001")
        response = self.client.get(reverse("me"), HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["username"], "S0001")
        self.assertEqual(response.data["role"], "student")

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
            {"username": "S0001", "password": "strong-pass-123"},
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
