import json
from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import patch

from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import status as http_status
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
from core.models import BaseModel

from .models import HistoryEntry, Phenophase, Photo, Plant, PublicationStatus, Species
from .tests import expired_auth_headers, make_plant, make_reference


class PlantModerationApiTests(APITestCase):
    """Публичная выдача, модерация, архив и история карточек растений."""

    @classmethod
    def setUpTestData(cls):
        cls.school = School.objects.create(name="Школа модерации")
        cls.foreign_school = School.objects.create(name="Другая школа модерации")
        cls.inactive_school = School.objects.create(name="Архивная школа модерации")
        cls.inactive_school.archive()
        cls.admin = User.objects.create_user(
            username="A0100",
            password=None,
            role=User.Role.ADMIN,
        )
        cls.teacher = User.objects.create_user(
            username="T0100",
            password=None,
            role=User.Role.TEACHER,
            approved_at=timezone.now(),
            approved_by=cls.admin,
            first_name="Имя модератора",
            last_name="Фамилия модератора",
        )
        cls.teacher_profile = TeacherProfile.objects.create(user=cls.teacher)
        cls.teacher_membership = SchoolMembership.objects.create(
            teacher=cls.teacher_profile,
            school=cls.school,
        )
        cls.student = User.objects.create_user(
            username="S0100",
            password=None,
            role=User.Role.STUDENT,
            first_name="Скрытое имя",
            last_name="Скрытая фамилия",
        )
        cls.student_profile = StudentProfile.objects.create(user=cls.student)
        cls.school_class = SchoolClass.objects.create(school=cls.school, name="7М")
        cls.student_membership = ClassMembership.objects.create(
            student=cls.student_profile,
            school_class=cls.school_class,
        )
        cls.teacher_without_profile = User.objects.create_user(
            username="T0101",
            password=None,
            role=User.Role.TEACHER,
            approved_at=timezone.now(),
            approved_by=cls.admin,
        )
        cls.teacher_without_membership = User.objects.create_user(
            username="T0102",
            password=None,
            role=User.Role.TEACHER,
            approved_at=timezone.now(),
            approved_by=cls.admin,
        )
        TeacherProfile.objects.create(user=cls.teacher_without_membership)
        cls.student_without_profile = User.objects.create_user(
            username="S0101",
            password=None,
            role=User.Role.STUDENT,
        )
        cls.student_without_membership = User.objects.create_user(
            username="S0102",
            password=None,
            role=User.Role.STUDENT,
        )
        StudentProfile.objects.create(user=cls.student_without_membership)
        cls.healthy, cls.needs_care, cls.species, cls.phenophase = make_reference()
        cls.other_species = Species.objects.create(name="Клён остролистный")
        cls.other_phenophase = Phenophase.objects.create(name="Цветение", order=3)
        cls.draft = make_plant(
            cls.school,
            cls.healthy,
            species=cls.species,
            phenophase=cls.phenophase,
            responsible_user=cls.student,
        )
        cls.pending = make_plant(
            cls.school,
            cls.healthy,
            publication_status=PublicationStatus.PENDING,
        )
        cls.published = make_plant(
            cls.school,
            cls.healthy,
            publication_status=PublicationStatus.PUBLISHED,
            responsible_user=cls.student,
        )
        cls.archived = make_plant(
            cls.school,
            cls.healthy,
            publication_status=PublicationStatus.PUBLISHED,
        )
        cls.archived.archive()
        cls.foreign_draft = make_plant(cls.foreign_school, cls.healthy)
        cls.foreign_pending = make_plant(
            cls.foreign_school,
            cls.healthy,
            publication_status=PublicationStatus.PENDING,
        )
        cls.foreign_published = make_plant(
            cls.foreign_school,
            cls.healthy,
            publication_status=PublicationStatus.PUBLISHED,
            responsible_user=cls.student,
        )
        cls.foreign_archived = make_plant(cls.foreign_school, cls.healthy)
        cls.foreign_archived.archive()
        cls.inactive_published = make_plant(
            cls.inactive_school,
            cls.healthy,
            publication_status=PublicationStatus.PUBLISHED,
        )

    def _auth(self, user):
        # Свежая модель исключает влияние кэша связей после отзыва доступа.
        self.client.force_authenticate(
            user=User.objects.get(pk=user.pk) if user is not None else None,
        )

    def _url(self, plant, action=None):
        url = reverse("plants-detail", args=[plant.pk])
        return f"{url}{action}/" if action else url

    def _history(self, plant):
        return HistoryEntry.objects.filter(
            object_type=HistoryEntry.ObjectType.PLANT,
            object_id=plant.pk,
        )

    def _payload(self, plant=None, **overrides):
        plant = plant or self.draft
        payload = {
            "name": plant.name,
            "place_description": plant.place_description,
            "planting_date": plant.planting_date.isoformat(),
            "latitude": plant.latitude,
            "longitude": plant.longitude,
            "species_id": plant.species_id,
            "status_id": plant.status_id,
            "phenophase_id": plant.phenophase_id,
        }
        payload.update(overrides)
        return payload

    def _post_action(self, plant, action, data=None, query=""):
        return self.client.post(
            self._url(plant, action) + query,
            data if data is not None else {},
            format="json",
        )

    def _snapshot(self, plant):
        return Plant.objects.filter(pk=plant.pk).values().get()

    def _assert_unchanged(self, plant, before, history_ids):
        self.assertEqual(self._snapshot(plant), before)
        self.assertEqual(
            set(HistoryEntry.objects.values_list("pk", flat=True)),
            history_ids,
        )

    def _assert_status_history(self, plant, old_value, new_value, user):
        plant.refresh_from_db()
        self.assertEqual(plant.publication_status, new_value)
        entry = self._history(plant).get(field="publication_status")
        self.assertEqual(entry.old_value, old_value)
        self.assertEqual(entry.new_value, new_value)
        self.assertEqual(entry.user_id, user.pk)

    def _assert_safe_public(self, data):
        self.assertNotIn("responsible_user", data)
        self.assertNotIn("responsible_user_id", data)
        encoded = json.dumps(data, ensure_ascii=False, default=str)
        for secret in (self.student.username, self.student.first_name, self.student.last_name):
            self.assertNotIn(secret, encoded)

    @contextmanager
    def _changed(self, obj, **fields):
        original = {field: getattr(obj, field) for field in fields}
        model = type(obj)
        model.objects.filter(pk=obj.pk).update(**fields)
        try:
            yield
        finally:
            model.objects.filter(pk=obj.pk).update(**original)

    def _assert_mutations_denied(self, user, expected_codes, moderator=False):
        requests = [
            ("patch", self.published, None, {"name": "Недопустимое изменение"}),
            ("put", self.published, None, self._payload(self.published, name="Подмена")),
            ("post", self.draft, "submit", {}),
        ]
        if moderator:
            requests.extend(
                [
                    ("post", self.pending, "publish", {}),
                    ("post", self.pending, "reject", {"reason": "Ошибка", "comment": "Исправить"}),
                    ("post", self.published, "archive", {}),
                    ("post", self.archived, "restore", {}),
                ]
            )
        for method, plant, action, payload in requests:
            with self.subTest(user=user.username, method=method, action=action):
                self._auth(user)
                before = self._snapshot(plant)
                history_ids = set(HistoryEntry.objects.values_list("pk", flat=True))
                response = getattr(self.client, method)(
                    self._url(plant, action) + "?public=1",
                    payload,
                    format="json",
                )
                self.assertIn(response.status_code, expected_codes, response.data)
                self._assert_unchanged(plant, before, history_ids)

    def test_anonymous_public_scope_and_safe_serialization(self):
        """Аноним видит только опубликованные неархивные растения действующих школ без ПДн."""
        response = self.client.get(reverse("plants-list"))
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(
            {item["id"] for item in response.data["results"]},
            {self.published.pk, self.foreign_published.pk},
        )
        for item in response.data["results"]:
            self._assert_safe_public(item)
        for plant in (self.published, self.foreign_published):
            with self.subTest(visible=plant.pk):
                detail = self.client.get(self._url(plant))
                self.assertEqual(detail.status_code, http_status.HTTP_200_OK)
                self._assert_safe_public(detail.data)
        for plant in (
            self.draft,
            self.pending,
            self.foreign_draft,
            self.foreign_pending,
            self.archived,
            self.foreign_archived,
            self.inactive_published,
        ):
            with self.subTest(hidden=plant.pk):
                detail = self.client.get(self._url(plant))
                self.assertEqual(detail.status_code, http_status.HTTP_404_NOT_FOUND)

    def test_public_flag_uses_same_scope_and_serializer_for_every_role(self):
        """Параметр public=1 даёт всем ролям ту же безопасную выдачу, что и анониму."""
        baseline = self.client.get(reverse("plants-list"))
        self.assertEqual(baseline.status_code, http_status.HTTP_200_OK)
        detail = self.client.get(self._url(self.foreign_published))
        self.assertEqual(detail.status_code, http_status.HTTP_200_OK)
        for user in (None, self.teacher, self.student, self.admin):
            with self.subTest(user=user):
                self._auth(user)
                response = self.client.get(reverse("plants-list"), {"public": "1"})
                self.assertEqual(response.status_code, http_status.HTTP_200_OK)
                self.assertEqual(response.data["results"], baseline.data["results"])
                self.assertEqual(response.data["count"], baseline.data["count"])
                response = self.client.get(self._url(self.foreign_published), {"public": "1"})
                self.assertEqual(response.status_code, http_status.HTTP_200_OK)
                self.assertEqual(response.data, detail.data)
                self._assert_safe_public(response.data)
                for hidden in (self.draft, self.pending, self.archived, self.inactive_published):
                    response = self.client.get(self._url(hidden), {"public": "1"})
                    self.assertEqual(response.status_code, http_status.HTTP_404_NOT_FOUND)

    def test_expired_jwt_does_not_break_public_plant_reads(self):
        """Просроченный access JWT не превращает публичные карточки в 401."""
        headers = expired_auth_headers(self.teacher)
        response = self.client.get(reverse("plants-list"), {"public": "1"}, **headers)
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        self.assertIn(self.published.pk, {item["id"] for item in response.data["results"]})

        response = self.client.get(self._url(self.published), {"public": "1"}, **headers)
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.published.pk)
        self._assert_safe_public(response.data)

        # На закрытых эндпоинтах просроченный токен по-прежнему не даёт доступ.
        response = self.client.get(self._url(self.published, "history"), **headers)
        self.assertEqual(response.status_code, http_status.HTTP_401_UNAUTHORIZED)

    def test_published_records_do_not_expand_authenticated_default_scope(self):
        """Публикация чужого растения не расширяет обычную школьную выдачу авторизованного."""
        for user in (self.teacher, self.student):
            with self.subTest(user=user):
                self._auth(user)
                response = self.client.get(reverse("plants-list"))
                self.assertEqual(response.status_code, http_status.HTTP_200_OK)
                self.assertEqual(
                    {item["id"] for item in response.data["results"]},
                    {self.draft.pk, self.pending.pk, self.published.pk},
                )
                response = self.client.get(self._url(self.foreign_published))
                self.assertEqual(response.status_code, http_status.HTTP_404_NOT_FOUND)
        self._auth(self.admin)
        response = self.client.get(reverse("plants-list"))
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        self.assertTrue(
            {self.draft.pk, self.foreign_draft.pk, self.foreign_published.pk}
            <= {item["id"] for item in response.data["results"]},
        )
        response = self.client.get(self._url(self.foreign_published))
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)

    def test_published_plant_can_be_updated_only_by_moderator(self):
        """Ученик правит draft/pending, а published — только учитель или администратор."""
        published = make_plant(
            self.school, self.healthy, publication_status=PublicationStatus.PUBLISHED,
        )
        draft = make_plant(self.school, self.healthy)
        pending = make_plant(
            self.school, self.healthy, publication_status=PublicationStatus.PENDING,
        )

        self._auth(self.student)
        response = self.client.patch(
            self._url(published), {"name": "Подмена публичной карточки"}, format="json",
        )
        self.assertEqual(response.status_code, http_status.HTTP_403_FORBIDDEN)
        published.refresh_from_db()
        self.assertEqual(published.name, "Дуб у спортзала")

        for plant in (draft, pending):
            with self.subTest(student_status=plant.publication_status):
                response = self.client.patch(
                    self._url(plant), {"name": "Правка ученика"}, format="json",
                )
                self.assertEqual(response.status_code, http_status.HTTP_200_OK)
                plant.refresh_from_db()
                self.assertEqual(plant.name, "Правка ученика")

        self._auth(self.teacher)
        response = self.client.patch(
            self._url(published), {"name": "Модераторская правка"}, format="json",
        )
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        published.refresh_from_db()
        self.assertEqual(published.name, "Модераторская правка")

    def test_foreign_actions_and_public_flag_cannot_bypass_school_scope(self):
        """Чужие карточки, включая опубликованные, нельзя менять через public=1 или действия."""
        requests = [
            ("patch", self.foreign_published, None, {"name": "Подмена"}),
            (
                "put",
                self.foreign_published,
                None,
                self._payload(self.foreign_published, name="Подмена"),
            ),
            ("post", self.foreign_draft, "submit", {}),
            ("post", self.foreign_pending, "publish", {}),
            ("post", self.foreign_pending, "reject", {"reason": "Ошибка", "comment": "Исправить"}),
            ("post", self.foreign_published, "archive", {}),
            ("post", self.foreign_archived, "restore", {}),
        ]
        for user in (self.teacher, self.student):
            self._auth(user)
            for method, plant, action, payload in requests:
                if user == self.student and action in ("publish", "reject", "archive", "restore"):
                    continue
                for query in ("", "?public=1", "?public=1&include_archived=1"):
                    if user == self.student and "include_archived" in query:
                        continue
                    with self.subTest(user=user, method=method, action=action, query=query):
                        before = self._snapshot(plant)
                        history_ids = set(HistoryEntry.objects.values_list("pk", flat=True))
                        response = getattr(self.client, method)(
                            self._url(plant, action) + query,
                            payload,
                            format="json",
                        )
                        self.assertEqual(response.status_code, http_status.HTTP_404_NOT_FOUND)
                        self._assert_unchanged(plant, before, history_ids)

    def test_anonymous_history_requires_authentication_even_for_public_plants(self):
        """История опубликованной карточки не открывается анониму даже с public=1."""
        for plant in (self.draft, self.published, self.foreign_published):
            for query in ("", "?public=1"):
                with self.subTest(plant=plant.pk, query=query):
                    response = self.client.get(self._url(plant, "history") + query)
                    self.assertEqual(response.status_code, http_status.HTTP_401_UNAUTHORIZED)

    def test_history_is_paginated_newest_first_and_contains_only_safe_fields(self):
        """История постранична, отсортирована от новых записей и раскрывает только роль автора."""
        entries = []
        now = timezone.now()
        for index, age in enumerate((3, 1, 2)):
            entry = HistoryEntry.objects.create(
                object_type=HistoryEntry.ObjectType.PLANT,
                object_id=self.published.pk,
                field="name",
                old_value=f"Имя {index}",
                new_value=f"Имя {index + 1}",
                user=self.teacher,
            )
            HistoryEntry.objects.filter(pk=entry.pk).update(created_at=now - timedelta(days=age))
            entries.append(entry)
        for object_type, object_id in (
            (HistoryEntry.ObjectType.PROJECT, self.published.pk),
            (HistoryEntry.ObjectType.PLANT, self.foreign_published.pk),
        ):
            HistoryEntry.objects.create(
                object_type=object_type,
                object_id=object_id,
                field="name",
                old_value="Чужое",
                new_value="Скрытое",
                user=self.admin,
            )
        expected_order = [entries[1].pk, entries[2].pk, entries[0].pk]
        fields = {
            "id",
            "object_type",
            "object_id",
            "field",
            "old_value",
            "new_value",
            "user_role",
            "created_at",
        }
        for user in (self.teacher, self.student, self.admin):
            with self.subTest(user=user):
                self._auth(user)
                first = self.client.get(self._url(self.published, "history"), {"page_size": 2})
                self.assertEqual(first.status_code, http_status.HTTP_200_OK)
                self.assertEqual(first.data["count"], 3)
                self.assertIsNone(first.data["previous"])
                self.assertIsNotNone(first.data["next"])
                self.assertEqual(len(first.data["results"]), 2)
                second = self.client.get(first.data["next"])
                self.assertEqual(second.status_code, http_status.HTTP_200_OK)
                self.assertEqual(second.data["count"], 3)
                self.assertIsNotNone(second.data["previous"])
                self.assertIsNone(second.data["next"])
                rows = first.data["results"] + second.data["results"]
                self.assertEqual([row["id"] for row in rows], expected_order)
                for row in rows:
                    self.assertEqual(set(row), fields)
                    entry = HistoryEntry.objects.get(pk=row["id"])
                    self.assertEqual(row["object_type"], HistoryEntry.ObjectType.PLANT)
                    self.assertEqual(row["object_id"], self.published.pk)
                    self.assertEqual(row["field"], entry.field)
                    self.assertEqual(row["old_value"], entry.old_value)
                    self.assertEqual(row["new_value"], entry.new_value)
                    self.assertEqual(row["user_role"], User.Role.TEACHER)
                    self.assertEqual(parse_datetime(row["created_at"]), entry.created_at)

    def test_foreign_published_history_remains_school_only(self):
        """История чужого опубликованного растения закрыта участникам другой школы."""
        for user in (self.teacher, self.student):
            self._auth(user)
            for query in ("", "?public=1"):
                with self.subTest(user=user, query=query):
                    response = self.client.get(self._url(self.foreign_published, "history") + query)
                    self.assertEqual(response.status_code, http_status.HTTP_404_NOT_FOUND)
        self._auth(self.admin)
        response = self.client.get(self._url(self.foreign_published, "history"))
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)

    def test_submit_records_history_for_own_members_and_admin_and_rejects_repeat(self):
        """Участник школы и администратор отправляют черновик с историей, повтор запрещён."""
        for user in (self.student, self.teacher, self.admin):
            with self.subTest(user=user):
                plant = make_plant(self.school, self.healthy)
                self._auth(user)
                response = self._post_action(plant, "submit")
                self.assertEqual(response.status_code, http_status.HTTP_200_OK)
                self._assert_status_history(plant, "draft", "pending", user)
                self.assertEqual(self._history(plant).count(), 1)
                before = self._snapshot(plant)
                history_ids = set(HistoryEntry.objects.values_list("pk", flat=True))
                response = self._post_action(plant, "submit")
                self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
                self._assert_unchanged(plant, before, history_ids)

    def test_publish_records_history_and_rejects_repeat(self):
        """Утверждённый учитель и администратор публикуют ожидающую карточку ровно один раз."""
        for user in (self.teacher, self.admin):
            with self.subTest(user=user):
                plant = make_plant(self.school, self.healthy, publication_status="pending")
                self._auth(user)
                response = self._post_action(plant, "publish")
                self.assertEqual(response.status_code, http_status.HTTP_200_OK)
                self._assert_status_history(plant, "pending", "published", user)
                self.assertEqual(self._history(plant).count(), 1)
                before = self._snapshot(plant)
                history_ids = set(HistoryEntry.objects.values_list("pk", flat=True))
                response = self._post_action(plant, "publish")
                self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
                self._assert_unchanged(plant, before, history_ids)

    def test_reject_records_status_and_json_reason_and_rejects_repeat(self):
        """Отклонение возвращает черновик и сохраняет причину с комментарием в истории."""
        payload = {"reason": "Неверные сведения", "comment": "Уточните вид растения"}
        for user in (self.teacher, self.admin):
            with self.subTest(user=user):
                plant = make_plant(self.school, self.healthy, publication_status="pending")
                self._auth(user)
                response = self._post_action(plant, "reject", payload)
                self.assertEqual(response.status_code, http_status.HTTP_200_OK)
                self._assert_status_history(plant, "pending", "draft", user)
                self.assertEqual(self._history(plant).count(), 2)
                reason = self._history(plant).get(field="moderation_reason")
                self.assertEqual(json.loads(reason.new_value), payload)
                self.assertEqual(reason.user_id, user.pk)
                before = self._snapshot(plant)
                history_ids = set(HistoryEntry.objects.values_list("pk", flat=True))
                response = self._post_action(plant, "reject", payload)
                self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
                self._assert_unchanged(plant, before, history_ids)

    def test_transitions_reject_every_invalid_source_status(self):
        """Действия не допускают переходов из состояний, не предусмотренных контрактом."""
        self._auth(self.teacher)
        for action, valid_source in (
            ("submit", "draft"),
            ("publish", "pending"),
            ("reject", "pending"),
        ):
            for source in PublicationStatus.values:
                if source == valid_source:
                    continue
                with self.subTest(action=action, source=source):
                    plant = make_plant(self.school, self.healthy, publication_status=source)
                    before = self._snapshot(plant)
                    history_ids = set(HistoryEntry.objects.values_list("pk", flat=True))
                    response = self._post_action(
                        plant,
                        action,
                        {"reason": "Ошибка", "comment": "Исправить"},
                    )
                    self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
                    self._assert_unchanged(plant, before, history_ids)

    def test_rejection_requires_both_nonblank_reason_and_comment(self):
        """Отсутствующая, пустая или пробельная причина либо комментарий запрещают отклонение."""
        self._auth(self.teacher)
        valid = {"reason": "Ошибка", "comment": "Проверьте координаты"}
        invalid_payloads = [{}]
        for field in valid:
            invalid_payloads.append({key: value for key, value in valid.items() if key != field})
            for value in (None, "", " \t\n "):
                invalid_payloads.append({**valid, field: value})
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                before = self._snapshot(self.pending)
                history_ids = set(HistoryEntry.objects.values_list("pk", flat=True))
                response = self._post_action(self.pending, "reject", payload)
                self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
                self._assert_unchanged(self.pending, before, history_ids)

    def test_students_cannot_moderate_archive_or_restore(self):
        """Ученик получает 403 при публикации, отклонении, архивации и восстановлении."""
        self._auth(self.student)
        for action, plant in (
            ("publish", self.pending),
            ("reject", self.pending),
            ("archive", self.published),
            ("restore", self.archived),
        ):
            with self.subTest(action=action):
                before = self._snapshot(plant)
                history_ids = set(HistoryEntry.objects.values_list("pk", flat=True))
                response = self._post_action(
                    plant,
                    action,
                    {"reason": "Ошибка", "comment": "Исправить"},
                )
                self.assertEqual(response.status_code, http_status.HTTP_403_FORBIDDEN)
                self._assert_unchanged(plant, before, history_ids)

    def test_photo_consent_is_checked_on_submit_and_publish(self):
        """Активное фото детей без согласия блокирует отправку и публикацию без изменений."""
        for action, source, user in (
            ("submit", "draft", self.student),
            ("publish", "pending", self.teacher),
            ("submit", "draft", self.admin),
            ("publish", "pending", self.admin),
        ):
            with self.subTest(action=action, user=user):
                plant = make_plant(self.school, self.healthy, publication_status=source)
                Photo.objects.create(
                    plant=plant,
                    author=self.teacher,
                    file="plants/photos/unsafe.jpg",
                    has_children=True,
                    consent=False,
                )
                self._auth(user)
                before = self._snapshot(plant)
                history_ids = set(HistoryEntry.objects.values_list("pk", flat=True))
                response = self._post_action(plant, action)
                self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
                self._assert_unchanged(plant, before, history_ids)

    def test_archived_or_safe_photos_do_not_block_submit_and_publish(self):
        """Архивные фото, фото без детей и фото с согласием не блокируют переходы."""
        self._auth(self.teacher)
        for action, source, target in (
            ("submit", "draft", "pending"),
            ("publish", "pending", "published"),
        ):
            for children, consent, archived in (
                (True, False, True),
                (True, True, False),
                (False, False, False),
            ):
                with self.subTest(
                    action=action, children=children, consent=consent, archived=archived
                ):
                    plant = make_plant(self.school, self.healthy, publication_status=source)
                    photo = Photo.objects.create(
                        plant=plant,
                        author=self.teacher,
                        file="plants/photos/safe.jpg",
                        has_children=children,
                        consent=consent,
                    )
                    if archived:
                        photo.archive()
                    response = self._post_action(plant, action)
                    self.assertEqual(response.status_code, http_status.HTTP_200_OK)
                    self._assert_status_history(plant, source, target, self.teacher)

    def test_photo_added_after_submit_is_checked_again_on_publish(self):
        """Фото без согласия, добавленное после отправки, заново блокирует публикацию."""
        self._auth(self.student)
        response = self._post_action(self.draft, "submit")
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        Photo.objects.create(
            plant=self.draft,
            author=self.student,
            file="plants/photos/late.jpg",
            has_children=True,
            consent=False,
        )
        self._auth(self.teacher)
        before = self._snapshot(self.draft)
        history_ids = set(HistoryEntry.objects.values_list("pk", flat=True))
        response = self._post_action(self.draft, "publish")
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self._assert_unchanged(self.draft, before, history_ids)

    def test_archive_restore_use_base_model_preserve_status_and_log_each_change(self):
        """Архив и восстановление через BaseModel сохраняют публикацию и запрещают повторы."""
        for user in (self.teacher, self.admin):
            self._auth(user)
            for publication_status in PublicationStatus.values:
                with self.subTest(user=user, publication_status=publication_status):
                    plant = make_plant(
                        self.school, self.healthy, publication_status=publication_status
                    )
                    for action in ("archive", "restore"):
                        old_archived_at = plant.archived_at
                        original = getattr(BaseModel, action)
                        with patch.object(
                            BaseModel, action, autospec=True, side_effect=original
                        ) as method:
                            response = self._post_action(plant, action)
                        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
                        method.assert_called_once()
                        self.assertEqual(method.call_args.args[0].pk, plant.pk)
                        plant.refresh_from_db()
                        self.assertEqual(plant.publication_status, publication_status)
                        self.assertEqual(plant.is_archived, action == "archive")
                        entry = self._history(plant).latest("pk")
                        self.assertEqual(entry.field, "archived_at")
                        self.assertEqual(entry.user_id, user.pk)
                        if old_archived_at is None:
                            self.assertEqual(entry.old_value, "")
                        else:
                            self.assertEqual(parse_datetime(entry.old_value), old_archived_at)
                        if plant.archived_at is None:
                            self.assertEqual(entry.new_value, "")
                        else:
                            self.assertEqual(parse_datetime(entry.new_value), plant.archived_at)
                        before = self._snapshot(plant)
                        history_ids = set(HistoryEntry.objects.values_list("pk", flat=True))
                        response = self._post_action(plant, action)
                        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
                        self._assert_unchanged(plant, before, history_ids)
                    self.assertEqual(self._history(plant).count(), 2)
                    self.assertFalse(
                        self._history(plant).filter(field="publication_status").exists()
                    )

    def test_include_archived_is_available_to_teacher_and_admin_with_school_scope(self):
        """Архив открывается учителю своей школы и администратору только по include_archived=1."""
        for user in (self.teacher, self.admin):
            with self.subTest(user=user):
                self._auth(user)
                response = self.client.get(reverse("plants-list"), {"include_archived": "1"})
                self.assertEqual(response.status_code, http_status.HTTP_200_OK)
                ids = {item["id"] for item in response.data["results"]}
                self.assertIn(self.archived.pk, ids)
                self.assertEqual(self.foreign_archived.pk in ids, user == self.admin)
                response = self.client.get(self._url(self.archived), {"include_archived": "1"})
                self.assertEqual(response.status_code, http_status.HTTP_200_OK)
                response = self.client.get(
                    self._url(self.foreign_archived), {"include_archived": "1"}
                )
                expected = (
                    http_status.HTTP_200_OK
                    if user == self.admin
                    else http_status.HTTP_404_NOT_FOUND
                )
                self.assertEqual(response.status_code, expected)
                response = self.client.get(
                    self._url(self.archived, "history"), {"include_archived": "1"}
                )
                self.assertEqual(response.status_code, http_status.HTTP_200_OK)
                response = self.client.get(self._url(self.archived, "history"))
                self.assertEqual(response.status_code, http_status.HTTP_404_NOT_FOUND)

    def test_student_include_archived_is_forbidden(self):
        """Ученик не может включить архив ни в списке, ни в карточке, ни в истории."""
        self._auth(self.student)
        for url in (
            reverse("plants-list"),
            self._url(self.published),
            self._url(self.archived),
            self._url(self.archived, "history"),
        ):
            with self.subTest(url=url):
                response = self.client.get(url, {"include_archived": "1"})
                self.assertEqual(response.status_code, http_status.HTTP_403_FORBIDDEN)

    def test_public_mode_cannot_expose_archives_with_include_archived(self):
        """Флаг включения архива не расширяет публичную выдачу даже для администратора."""
        for user in (None, self.teacher, self.admin):
            with self.subTest(user=user):
                self._auth(user)
                query = {"public": "1", "include_archived": "1"}
                response = self.client.get(reverse("plants-list"), query)
                self.assertEqual(response.status_code, http_status.HTTP_200_OK)
                self.assertEqual(
                    {item["id"] for item in response.data["results"]},
                    {self.published.pk, self.foreign_published.pk},
                )
                response = self.client.get(self._url(self.archived), query)
                self.assertEqual(response.status_code, http_status.HTTP_404_NOT_FOUND)

    def test_publication_status_is_explicitly_rejected_on_create_put_and_patch(self):
        """Прямое указание publication_status всегда даёт 400, а не молча игнорируется."""
        self._auth(self.teacher)
        for method in ("post", "put", "patch"):
            for value in ("draft", "pending", "published", "invalid", "", None):
                with self.subTest(method=method, value=value):
                    before = self._snapshot(self.draft)
                    history_ids = set(HistoryEntry.objects.values_list("pk", flat=True))
                    count = Plant.objects.count()
                    url = reverse("plants-list") if method == "post" else self._url(self.draft)
                    response = getattr(self.client, method)(
                        url,
                        self._payload(name="Подмена", publication_status=value),
                        format="json",
                    )
                    self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
                    self.assertIn("publication_status", response.data)
                    self.assertEqual(Plant.objects.count(), count)
                    self._assert_unchanged(self.draft, before, history_ids)
        self._auth(self.admin)
        for method in ("put", "patch"):
            with self.subTest(admin_method=method):
                before = self._snapshot(self.draft)
                history_ids = set(HistoryEntry.objects.values_list("pk", flat=True))
                response = getattr(self.client, method)(
                    self._url(self.draft),
                    self._payload(publication_status="published"),
                    format="json",
                )
                self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
                self.assertIn("publication_status", response.data)
                self._assert_unchanged(self.draft, before, history_ids)

    def test_archived_at_is_read_only_on_create_put_and_patch(self):
        """Запись archived_at через CRUD не архивирует растение и не создаёт архивную историю."""
        self._auth(self.teacher)
        for method in ("post", "put", "patch"):
            with self.subTest(method=method):
                payload = self._payload(archived_at=timezone.now().isoformat())
                url = reverse("plants-list") if method == "post" else self._url(self.draft)
                response = getattr(self.client, method)(url, payload, format="json")
                expected = (
                    http_status.HTTP_201_CREATED if method == "post" else http_status.HTTP_200_OK
                )
                self.assertEqual(response.status_code, expected)
                plant = Plant.objects.get(pk=response.data["id"])
                self.assertIsNone(plant.archived_at)
                self.assertFalse(self._history(plant).filter(field="archived_at").exists())

    def test_put_and_patch_log_key_fields_with_reference_ids_and_skip_unchanged_values(self):
        """PUT и PATCH пишут историю ключевых полей с ID справочников без дублей."""
        self._auth(self.teacher)
        for method in ("patch", "put"):
            with self.subTest(method=method):
                plant = make_plant(
                    self.school,
                    self.healthy,
                    species=self.species,
                    phenophase=self.phenophase,
                )
                changes = {
                    "name": "Новое название",
                    "species_id": self.other_species.pk,
                    "status_id": self.needs_care.pk,
                    "phenophase_id": self.other_phenophase.pk,
                    "latitude": 45.123,
                    "longitude": 38.456,
                }
                expected = {
                    "name": (plant.name, changes["name"]),
                    "species": (str(self.species.pk), str(self.other_species.pk)),
                    "status": (str(self.healthy.pk), str(self.needs_care.pk)),
                    "phenophase": (str(self.phenophase.pk), str(self.other_phenophase.pk)),
                    "latitude": (str(plant.latitude), str(changes["latitude"])),
                    "longitude": (str(plant.longitude), str(changes["longitude"])),
                }
                payload = self._payload(plant, **changes) if method == "put" else changes
                response = getattr(self.client, method)(self._url(plant), payload, format="json")
                self.assertEqual(response.status_code, http_status.HTTP_200_OK)
                plant.refresh_from_db()
                for field, value in changes.items():
                    self.assertEqual(getattr(plant, field), value)
                rows = list(self._history(plant))
                self.assertEqual(len(rows), len(expected))
                self.assertEqual({row.field for row in rows}, set(expected))
                for row in rows:
                    self.assertEqual((row.old_value, row.new_value), expected[row.field])
                    self.assertEqual(row.user_id, self.teacher.pk)
                history_ids = {row.pk for row in rows}
                response = getattr(self.client, method)(self._url(plant), payload, format="json")
                self.assertEqual(response.status_code, http_status.HTTP_200_OK)
                self.assertEqual(
                    set(self._history(plant).values_list("pk", flat=True)), history_ids
                )

    def test_unchanged_updates_do_not_create_initial_history(self):
        """Отправка исходных значений через PUT и PATCH не создаёт историю изменений."""
        self._auth(self.teacher)
        for method in ("put", "patch"):
            with self.subTest(method=method):
                response = getattr(self.client, method)(
                    self._url(self.draft),
                    self._payload(),
                    format="json",
                )
                self.assertEqual(response.status_code, http_status.HTTP_200_OK)
                self.assertFalse(self._history(self.draft).exists())

    def test_full_rejection_resubmission_and_publication_cycle(self):
        """Черновик проходит отклонение, повторную отправку и публикацию в публичном API."""
        for user, action, expected in (
            (self.student, "submit", "pending"),
            (self.teacher, "reject", "draft"),
            (self.student, "submit", "pending"),
            (self.teacher, "publish", "published"),
        ):
            self._auth(user)
            response = self._post_action(
                self.draft, action, {"reason": "Проверка", "comment": "Уточнить"},
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data["publication_status"], expected)
        self._auth(None)
        self.assertEqual(self.client.get(self._url(self.draft)).status_code, 200)
        self.assertEqual(self._history(self.draft).count(), 5)

    def test_unknown_species_requires_request_approval(self):
        """Неизвестный вид нельзя подтвердить обычным PUT или PATCH даже администратору."""
        for user in (self.student, self.teacher, self.admin):
            self._auth(user)
            for method in ("put", "patch"):
                with self.subTest(user=user, method=method):
                    before = self._snapshot(self.pending)
                    history_ids = set(HistoryEntry.objects.values_list("pk", flat=True))
                    response = getattr(self.client, method)(
                        self._url(self.pending),
                        self._payload(self.pending, species_id=self.species.pk), format="json",
                    )
                    self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
                    self.assertIn("species_id", response.data)
                    self._assert_unchanged(self.pending, before, history_ids)

    def test_unapproved_teacher_cannot_mutate_even_with_active_membership(self):
        """Учитель без approved_at не получает права записи через действующее закрепление."""
        with self._changed(self.teacher, approved_at=None):
            self._assert_mutations_denied(
                self.teacher,
                (http_status.HTTP_404_NOT_FOUND,),
                moderator=True,
            )

    def test_teacher_access_is_revoked_with_account_profile_membership_or_school(self):
        """Отключение учётной записи, профиля, закрепления или школы отзывает права учителя."""
        for obj, fields in (
            (self.teacher, {"is_active": False}),
            (self.teacher, {"archived_at": timezone.now()}),
            (self.teacher_profile, {"archived_at": timezone.now()}),
            (self.teacher_membership, {"archived_at": timezone.now()}),
            (self.school, {"archived_at": timezone.now()}),
        ):
            with (
                self.subTest(model=type(obj).__name__, fields=fields),
                self._changed(obj, **fields),
            ):
                # Отзыв может закрыть запрос на уровне разрешений или школьной выборки.
                self._assert_mutations_denied(
                    self.teacher,
                    (http_status.HTTP_403_FORBIDDEN, http_status.HTTP_404_NOT_FOUND),
                    moderator=True,
                )

    def test_student_access_is_revoked_with_account_profile_class_membership_or_school(self):
        """Неактивная учётка, профиль, класс, членство или школа запрещают запись ученику."""
        for obj, fields in (
            (self.student, {"is_active": False}),
            (self.student, {"archived_at": timezone.now()}),
            (self.student_profile, {"archived_at": timezone.now()}),
            (self.school_class, {"archived_at": timezone.now()}),
            (self.student_membership, {"archived_at": timezone.now()}),
            (self.school, {"archived_at": timezone.now()}),
        ):
            with (
                self.subTest(model=type(obj).__name__, fields=fields),
                self._changed(obj, **fields),
            ):
                self._assert_mutations_denied(
                    self.student,
                    (http_status.HTTP_403_FORBIDDEN, http_status.HTTP_404_NOT_FOUND),
                )

    def test_missing_profile_or_membership_does_not_grant_public_plant_write_access(self):
        """Отсутствие профиля или школьной привязки не даёт прав записи публичной карточки."""
        for user in (
            self.teacher_without_profile,
            self.teacher_without_membership,
            self.student_without_profile,
            self.student_without_membership,
        ):
            with self.subTest(user=user):
                self._assert_mutations_denied(
                    user,
                    (http_status.HTTP_403_FORBIDDEN, http_status.HTTP_404_NOT_FOUND),
                    moderator=user.role == User.Role.TEACHER,
                )

    def test_transition_and_history_roll_back_together_when_history_save_fails(self):
        """Ошибка записи истории откатывает каждый переход вместе с уже записанной историей."""
        self._auth(self.teacher)
        original_save = HistoryEntry.save

        def save_then_fail(entry, *args, **kwargs):
            original_save(entry, *args, **kwargs)
            raise RuntimeError("Сбой записи истории")

        for action, plant in (
            ("submit", self.draft),
            ("publish", self.pending),
            ("reject", self.pending),
            ("archive", self.published),
            ("restore", self.archived),
        ):
            with self.subTest(action=action):
                before = self._snapshot(plant)
                history_ids = set(HistoryEntry.objects.values_list("pk", flat=True))
                with patch.object(HistoryEntry, "save", autospec=True, side_effect=save_then_fail):
                    with self.assertRaisesMessage(RuntimeError, "Сбой записи истории"):
                        self._post_action(
                            plant, action, {"reason": "Ошибка", "comment": "Исправить"}
                        )
                self._assert_unchanged(plant, before, history_ids)

    def test_rejection_rolls_back_if_second_history_entry_fails(self):
        """Сбой второй записи отклонения откатывает статус, причину и первую запись истории."""
        self._auth(self.teacher)
        before = self._snapshot(self.pending)
        history_ids = set(HistoryEntry.objects.values_list("pk", flat=True))
        original_save = HistoryEntry.save
        calls = []

        def fail_second(entry, *args, **kwargs):
            original_save(entry, *args, **kwargs)
            calls.append(entry.field)
            if len(calls) == 2:
                raise RuntimeError("Сбой второй записи")

        with patch.object(HistoryEntry, "save", autospec=True, side_effect=fail_second):
            with self.assertRaisesMessage(RuntimeError, "Сбой второй записи"):
                self._post_action(
                    self.pending, "reject", {"reason": "Ошибка", "comment": "Исправить"}
                )
        self.assertEqual(set(calls), {"publication_status", "moderation_reason"})
        self._assert_unchanged(self.pending, before, history_ids)

    def test_key_field_updates_and_history_roll_back_together(self):
        """Сбой истории при PUT или PATCH откатывает поля карточки и частично записанный журнал."""
        self._auth(self.teacher)
        original_save = HistoryEntry.save
        for method in ("put", "patch"):
            with self.subTest(method=method):
                before = self._snapshot(self.draft)
                history_ids = set(HistoryEntry.objects.values_list("pk", flat=True))
                calls = []

                def fail_second(entry, *args, **kwargs):
                    original_save(entry, *args, **kwargs)
                    calls.append(entry.field)
                    if len(calls) == 2:
                        raise RuntimeError("Сбой истории полей")

                with patch.object(HistoryEntry, "save", autospec=True, side_effect=fail_second):
                    with self.assertRaisesMessage(RuntimeError, "Сбой истории полей"):
                        getattr(self.client, method)(
                            self._url(self.draft),
                            self._payload(name="Откатить", latitude=45.999),
                            format="json",
                        )
                self.assertEqual(set(calls), {"name", "latitude"})
                self._assert_unchanged(self.draft, before, history_ids)
