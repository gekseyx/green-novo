import re

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import School, SchoolClass, StudentProfile, TeacherProfile, User


class CreateDemoDataTests(TestCase):
    def test_creates_admin_and_is_idempotent(self):
        """Seed создаёт тестового админа A0001/demo1234 и не падает на повторе."""
        call_command("create_demo_data")
        call_command("create_demo_data")

        admin = User.objects.get(username="A0001")
        self.assertEqual(admin.role, User.Role.ADMIN)
        self.assertTrue(admin.check_password("demo1234"))
        self.assertTrue(self.client.login(username="A0001", password="demo1234"))
        # Идемпотентность: админ в единственном экземпляре
        self.assertEqual(User.objects.filter(username="A0001").count(), 1)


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


class StudentRegistrationApiTests(APITestCase):
    """Сценарий: учитель получает ссылку класса, ученик по ней создаёт учётную запись."""

    def setUp(self):
        self.school = School.objects.create(name="Школа №1")
        self.teacher = User.objects.create_user(
            username="T0001", password="strong-pass-123", role=User.Role.TEACHER
        )
        self.teacher_profile = TeacherProfile.objects.create(user=self.teacher, school=self.school)
        self.class_7a = SchoolClass.objects.create(
            school=self.school, name="7А", teacher=self.teacher
        )
        self.class_7b = SchoolClass.objects.create(school=self.school, name="7Б")

    def _auth(self):
        response = self.client.post(
            reverse("token_obtain_pair"),
            {"username": "T0001", "password": "strong-pass-123"},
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
            responsible_teacher=self.teacher_profile
        )
        other_school = School.objects.create(name="Школа №2")
        other_teacher = User.objects.create_user(
            username="T0002", password="strong-pass-123", role=User.Role.TEACHER
        )
        TeacherProfile.objects.create(user=other_teacher, school=other_school)
        SchoolClass.objects.create(school=other_school, name="5А", teacher=other_teacher)

        response = self.client.get(reverse("teacher_classes"), **self._auth())
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([c["name"] for c in response.data], ["7А", "7Б"])

    def test_teacher_classes_requires_teacher(self):
        """Школьнику и без роли учителя endpoint недоступен."""
        student = User.objects.create_user(username="S0001", password="strong-pass-123")
        access = self.client.post(
            reverse("token_obtain_pair"),
            {"username": "S0001", "password": "strong-pass-123"},
            format="json",
        ).data["access"]
        response = self.client.get(
            reverse("teacher_classes"), HTTP_AUTHORIZATION=f"Bearer {access}"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(StudentProfile.objects.filter(user=student).exists())

    def test_student_registration_flow(self):
        """Ученик регистрируется по ссылке класса и входит по коду и паролю."""
        response = self.client.post(
            reverse("student_registration"),
            {"class_id": str(self.class_7a.pk), "password": "ученик-пароль-1"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["username"], "S0001")
        self.assertEqual(response.data["class_name"], "7А")
        self.assertEqual(response.data["school_name"], "Школа №1")

        profile = StudentProfile.objects.get(user__username="S0001")
        self.assertEqual(profile.school_class, self.class_7a)
        self.assertEqual(profile.school, self.school)

        # Вход по выданному коду
        login = self.client.post(
            reverse("token_obtain_pair"),
            {"username": "S0001", "password": "ученик-пароль-1"},
            format="json",
        )
        self.assertEqual(login.status_code, status.HTTP_200_OK)

    def test_student_registration_unknown_class_rejected(self):
        import uuid

        response = self.client.post(
            reverse("student_registration"),
            {"class_id": str(uuid.uuid4()), "password": "ученик-пароль-1"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(User.objects.filter(role=User.Role.STUDENT).exists())

    def test_student_registration_archived_class_rejected(self):
        self.class_7a.archive()
        response = self.client.post(
            reverse("student_registration"),
            {"class_id": str(self.class_7a.pk), "password": "ученик-пароль-1"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_student_registration_weak_password_rejected(self):
        """Пароль проверяется стандартными валидаторами Django (цифровой — слабый)."""
        response = self.client.post(
            reverse("student_registration"),
            {"class_id": str(self.class_7a.pk), "password": "12345678"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", response.data)
        self.assertFalse(User.objects.filter(role=User.Role.STUDENT).exists())

    def test_student_registration_class_info_public(self):
        """Публичные данные класса из ссылки доступны без авторизации."""
        response = self.client.get(
            reverse("student_registration_class", args=[self.class_7a.pk])
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data,
            {"class_id": str(self.class_7a.pk), "class_name": "7А", "school_name": "Школа №1"},
        )

        unknown = self.client.get(
            reverse("student_registration_class", args=["00000000-0000-0000-0000-000000000000"])
        )
        self.assertEqual(unknown.status_code, status.HTTP_404_NOT_FOUND)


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

    def test_me_profile_for_student(self):
        """У школьника в /me/ приходят школа, класс и учитель его класса."""
        school = School.objects.create(name="Школа №1")
        teacher = User.objects.create_user(
            username="T0001", password="strong-pass-123", role=User.Role.TEACHER,
            first_name="Иван", last_name="Иванов",
        )
        TeacherProfile.objects.create(user=teacher, school=school)
        school_class = SchoolClass.objects.create(school=school, name="7А", teacher=teacher)
        StudentProfile.objects.create(
            user=self.user, school=school, school_class=school_class
        )

        access = self._get_access_token("S0001")
        response = self.client.get(reverse("me"), HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["role_display"], "Школьник")
        self.assertEqual(
            response.data["profile"],
            {
                "school": "Школа №1",
                "school_class": "7А",
                "responsible": {"username": "T0001", "name": "Иванов Иван"},
            },
        )

    def test_me_profile_for_teacher(self):
        """У учителя — школа и ответственный учитель школы; класса нет."""
        school = School.objects.create(name="Школа №1")
        teacher = User.objects.create_user(
            username="T0002", password="strong-pass-123", role=User.Role.TEACHER
        )
        TeacherProfile.objects.create(user=teacher, school=school)
        responsible = User.objects.create_user(
            username="T0001", password="strong-pass-123", role=User.Role.TEACHER
        )
        responsible_profile = TeacherProfile.objects.create(user=responsible, school=school)
        school.responsible_teacher = responsible_profile
        school.save()

        access = self._get_access_token("T0002")
        response = self.client.get(reverse("me"), HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["role_display"], "Учитель")
        self.assertEqual(
            response.data["profile"],
            {
                "school": "Школа №1",
                "school_class": None,
                "responsible": {"username": "T0001", "name": None},
            },
        )

    def test_me_profile_without_bindings(self):
        """Без профиля (например, администратор) поля контекста пустые."""
        User.objects.create_user(
            username="A0001", password="strong-pass-123", role=User.Role.ADMIN
        )

        access = self._get_access_token("A0001")
        response = self.client.get(reverse("me"), HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["profile"],
            {"school": None, "school_class": None, "responsible": None},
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
