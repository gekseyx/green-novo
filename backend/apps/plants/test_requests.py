import json
from datetime import time
from importlib import import_module
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

from django.apps import apps
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.db.models import QuerySet
from django.test import override_settings
from django.urls import resolve, reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from PIL import Image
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

from .models import HistoryEntry, Plant, Request, Species, Status
from .tests import make_plant, make_reference


class PlantRequestsApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.school = School.objects.create(name="Request school")
        cls.foreign_school = School.objects.create(name="Other request school")
        cls.closed_school = School.objects.create(name="Archived request school")
        cls.closed_school.archive()
        cls.admin = User.objects.create_user(username="A0200", password=None, role="admin")
        for index, name in enumerate(("teacher", "curator", "foreign_curator")):
            user = User.objects.create_user(
                username=f"T020{index}", password=None, role="teacher",
                approved_at=timezone.now(), approved_by=cls.admin,
            )
            profile = TeacherProfile.objects.create(user=user)
            school = cls.foreign_school if name == "foreign_curator" else cls.school
            membership = SchoolMembership.objects.create(teacher=profile, school=school)
            setattr(cls, name, user)
            setattr(cls, f"{name}_profile", profile)
            setattr(cls, f"{name}_membership", membership)
        for school, profile in (
            (cls.school, cls.curator_profile), (cls.foreign_school, cls.foreign_curator_profile),
        ):
            school.responsible_teacher = profile
            school.save(update_fields=["responsible_teacher"])
        cls.student = User.objects.create_user(username="S0200", password=None, role="student")
        cls.student_profile = StudentProfile.objects.create(user=cls.student)
        school_class = SchoolClass.objects.create(school=cls.school, name="7R")
        cls.student_membership = ClassMembership.objects.create(
            student=cls.student_profile, school_class=school_class,
        )
        cls.healthy, _, cls.species, _ = make_reference()
        cls.selected = Species.objects.create(name="Silver birch")
        cls.replacement_status = Status.objects.create(name="Требуется замена", color="#e53935")
        cls.plant = make_plant(cls.school, cls.healthy, species=cls.species)
        cls.new_plant = make_plant(cls.school, cls.healthy)
        cls.foreign_plant = make_plant(cls.foreign_school, cls.healthy)
        cls.archived_plant = make_plant(cls.school, cls.healthy)
        cls.archived_plant.archive()
        cls.closed_plant = make_plant(cls.closed_school, cls.healthy)

    def _auth(self, user):
        self.actor = User.objects.get(pk=user.pk) if user else None
        self.client.force_authenticate(user=self.actor)

    def _url(self, request=None, action=None):
        if request is None:
            return reverse("plant-requests-list")
        name = f"plant-requests-{action or 'detail'}"
        return reverse(name, args=[request.pk])

    def _state(self, models=(Request, Plant, Species, HistoryEntry)):
        return [list(model.objects.order_by("pk").values()) for model in models]

    def _post(self, url, payload, expected=200, format="json"):
        before = self._state()
        response = self.client.post(url, payload, format=format)
        self.assertEqual(response.status_code, expected, response.data)
        if expected >= 400:
            self.assertEqual(self._state(), before)
        return response

    def _create(self, expected=201, **fields):
        payload = dict(
            type="new_species", proposed_species="New species", problem_description="Why",
        )
        payload.update(fields)
        return self._post(self._url(), payload, expected)

    def _request(self, **fields):
        data = dict(type="correction", school=self.school, plant=self.plant,
                    proposed_species="New species", problem_description="Why", author=self.student)
        data.update(fields)
        return Request.objects.create(**data)

    def _decide(self, request, action="approve", expected=200, **payload):
        if action == "reject" and "reason" not in payload:
            payload["reason"] = "Причина отклонения"
        started = timezone.now()
        decisions = HistoryEntry.objects.filter(field="request_status")
        count = decisions.count()
        response = self._post(self._url(request, action), payload, expected)
        if expected == 200:
            request.refresh_from_db()
            decision = "approved" if action == "approve" else "rejected"
            self.assertEqual(request.status, decision)
            self.assertEqual(response.data["status"], decision)
            self.assertEqual(request.curator_id, self.actor.pk)
            self.assertLessEqual(started, request.resolved_at)
            self.assertLessEqual(request.resolved_at, timezone.now())
            self.assertEqual(decisions.count(), count + int(request.plant_id is not None))
            if request.plant_id:
                entry = HistoryEntry.objects.filter(
                    object_type="plant", object_id=request.plant_id, field="request_status",
                ).latest("pk")
                self.assertEqual((entry.old_value, entry.new_value), ("pending", decision))
                self.assertEqual(entry.user_id, request.curator_id)
        return response

    def test_routes_authentication_scope_and_archived_requests(self):
        own = self._request()
        foreign = self._request(school=self.foreign_school, plant=self.foreign_plant)
        hidden = self._request()
        hidden.archive()
        closed = self._request(school=self.closed_school, plant=self.closed_plant)
        self.assertEqual(self._url(), "/api/v1/plants/requests/")
        self.assertEqual(resolve(self._url()).url_name, "plant-requests-list")
        for url in (self._url(), self._url(own), self._url() + "?public=1"):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 401)
            self.assertTrue(response["WWW-Authenticate"].startswith("Bearer"))
        self._create(expected=401)
        for action in ("approve", "reject"):
            self._decide(own, action, expected=401)
        for user in (self.student, self.teacher, self.curator, self.admin):
            self._auth(user)
            for query in ("", "?public=1&include_archived=1"):
                response = self.client.get(self._url() + query)
                self.assertEqual(response.status_code, 200)
                expected = {own.pk, foreign.pk} if user == self.admin else {own.pk}
                self.assertEqual({row["id"] for row in response.data["results"]}, expected)
                for request in (own, foreign, hidden, closed):
                    code = 200 if request.pk in expected else 404
                    self.assertEqual(self.client.get(self._url(request) + query).status_code, code)
            for action in ("approve", "reject"):
                self._decide(hidden, action, expected=404)

    def test_mine_filters_author_without_exposing_identity(self):
        authors = (self.student, self.teacher, self.curator, self.admin)
        items = {user.pk: self._request(author=user) for user in authors}
        for user in authors:
            with self.subTest(role=user.role, user=user.pk):
                self._auth(user)
                response = self.client.get(self._url(), {"mine": "1"})
                self.assertEqual(response.status_code, 200, response.data)
                self.assertEqual(response.data["count"], 1)
                row = response.data["results"][0]
                self.assertEqual(row["id"], items[user.pk].pk)
                self.assertEqual(row["author_role"], user.role)
                self.assertEqual(set(row), {
                    "id", "type", "school", "plant", "new_plant", "proposed_species",
                    "group_and_form", "watering_interval_days", "watering_norm_ml",
                    "photo_file", "problem_description", "author_role", "curator_role",
                    "status", "resolved_at", "decision_reason", "created_at", "updated_at",
                    "archived_at",
                })

    def test_mine_absent_or_zero_preserves_schoolwide_scope(self):
        own = self._request()
        other = self._request(author=self.teacher)
        foreign = self._request(school=self.foreign_school, plant=self.foreign_plant)
        for user in (self.student, self.teacher, self.curator, self.admin):
            self._auth(user)
            expected = {own.pk, other.pk}
            if user == self.admin:
                expected.add(foreign.pk)
            for query in ({}, {"mine": "0"}):
                with self.subTest(user=user.pk, query=query):
                    response = self.client.get(self._url(), query)
                    self.assertEqual(response.status_code, 200, response.data)
                    self.assertEqual({row["id"] for row in response.data["results"]}, expected)

    def test_mine_combines_with_status(self):
        self._auth(self.student)
        for requested_status in Request.Status.values:
            own = self._request(status=requested_status)
            self._request(author=self.teacher, status=requested_status)
            with self.subTest(status=requested_status):
                response = self.client.get(self._url(), {"mine": "1", "status": requested_status})
                self.assertEqual(response.status_code, 200, response.data)
                self.assertEqual([row["id"] for row in response.data["results"]], [own.pk])
        response = self.client.get(self._url(), {"mine": "1", "status": "unknown"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("status", response.data)

    def test_mine_preserves_foreign_school_and_archive_restrictions(self):
        for user in (self.student, self.teacher, self.admin):
            own = self._request(author=user)
            foreign = self._request(
                author=user, school=self.foreign_school, plant=self.foreign_plant,
            )
            self._request(author=user, school=self.closed_school, plant=self.closed_plant)
            hidden = self._request(author=user)
            hidden.archive()
            self._auth(user)
            with self.subTest(user=user.pk):
                response = self.client.get(self._url(), {"mine": "1", "include_archived": "1"})
                self.assertEqual(response.status_code, 200, response.data)
                expected = {own.pk, foreign.pk} if user == self.admin else {own.pk}
                self.assertEqual({row["id"] for row in response.data["results"]}, expected)

    def test_mine_requires_active_membership_and_school(self):
        for user, membership, profile in (
            (self.student, self.student_membership, self.student_profile),
            (self.teacher, self.teacher_membership, self.teacher_profile),
        ):
            self._request(author=user)
            for obj in (membership, profile, self.school):
                with self.subTest(user=user.pk, archived=type(obj).__name__):
                    obj.archive()
                    try:
                        self._auth(user)
                        response = self.client.get(self._url(), {"mine": "1"})
                        self.assertEqual(response.status_code, 200, response.data)
                        self.assertEqual(response.data["results"], [])
                    finally:
                        obj.restore()

    def test_mine_invalid_values_return_russian_validation_error(self):
        self._auth(self.student)
        for value in ("", "2", "-1", "true", "false", "01", " 1", "unknown"):
            with self.subTest(mine=value):
                response = self.client.get(self._url(), {"mine": value})
                self.assertEqual(response.status_code, 400, response.data)
                self.assertEqual(response.data["mine"], ["Допустимые значения: 0 или 1."])

    def test_mine_does_not_affect_detail_or_decisions(self):
        self._auth(self.curator)
        for mine in ("0", "1", "invalid", ""):
            for action in ("approve", "reject"):
                with self.subTest(mine=mine, action=action):
                    item = self._request()
                    response = self.client.get(self._url(item), {"mine": mine})
                    self.assertEqual(response.status_code, 200, response.data)
                    self.assertEqual(response.data["id"], item.pk)
                    payload = {"reason": "Не подходит"} if action == "reject" else {}
                    response = self._post(self._url(item, action) + f"?mine={mine}", payload)
                    item.refresh_from_db()
                    expected = "approved" if action == "approve" else "rejected"
                    self.assertEqual(item.status, expected)
                    self.assertEqual(response.data["status"], expected)
                    self.assertEqual(item.curator_id, self.curator.pk)
        foreign = self._request(school=self.foreign_school, plant=self.foreign_plant)
        self.assertEqual(self.client.get(self._url(foreign), {"mine": "1"}).status_code, 404)
        for action in ("approve", "reject"):
            self._post(self._url(foreign, action) + "?mine=1", {}, 404)
        self._auth(self.teacher)
        item = self._request()
        for action in ("approve", "reject"):
            self._post(self._url(item, action) + "?mine=1", {}, 403)

    def test_create_roles_read_only_fields_and_unsupported_methods(self):
        for user in (self.student, self.teacher):
            self._auth(user)
            response = self._create(
                plant=None, school=self.foreign_school.pk, author=self.admin.pk,
                status="approved", curator=self.curator.pk, resolved_at=timezone.now().isoformat(),
            )
            request = Request.objects.get(pk=response.data["id"])
            self.assertEqual((request.school_id, request.author_id), (self.school.pk, user.pk))
            self.assertEqual(request.status, "pending")
            self.assertEqual(request.type, "new_species")
            self.assertEqual(request.proposed_species, "New species")
            self.assertEqual(request.problem_description, "Why")
            self.assertIsNone(request.plant_id)
            self.assertIsNone(request.curator_id)
            self.assertIsNone(request.resolved_at)
            for method in ("patch", "put", "delete"):
                before = self._state()
                response = getattr(self.client, method)(self._url(request), {}, format="json")
                self.assertEqual(response.status_code, 405)
                self.assertEqual(self._state(), before)
        self._auth(self.admin)
        self._create(expected=403)

    def test_replacement_creation_stores_links_and_membership_loss_blocks_linked_create(self):
        self._auth(self.student)
        before = self._state((Plant, Species, HistoryEntry))
        response = self._create(
            type="replacement", plant=self.plant.pk, new_plant=self.new_plant.pk,
        )
        request = Request.objects.get(pk=response.data["id"])
        self.assertEqual(
            (request.plant_id, request.new_plant_id), (self.plant.pk, self.new_plant.pk),
        )
        self.assertEqual(self._state((Plant, Species, HistoryEntry)), before)
        for user, membership in (
            (self.student, self.student_membership), (self.teacher, self.teacher_membership),
        ):
            membership.archive()
            self._auth(user)
            self._create(expected=404, type="correction", plant=self.plant.pk)

    def test_multi_school_link_selects_second_school_and_unlinked_uses_first_active(self):
        SchoolMembership.objects.create(teacher=self.teacher_profile, school=self.foreign_school)
        self._auth(self.teacher)
        for fields, school in (
            ({"plant": self.foreign_plant.pk}, self.foreign_school), ({}, self.school),
        ):
            response = self._create(**fields)
            self.assertEqual(Request.objects.get(pk=response.data["id"]).school_id, school.pk)
        self.teacher_membership.archive()
        response = self._create()
        request = Request.objects.get(pk=response.data["id"])
        self.assertEqual(request.school_id, self.foreign_school.pk)

    def test_create_validation_and_link_scope(self):
        self._auth(self.student)
        for fields in (
            {"type": "unknown"}, {"proposed_species": " \t "}, {"proposed_species": None},
            {"problem_description": ""}, {"problem_description": None},
            {"type": "correction"}, {"type": "replacement", "plant": None},
            {"watering_interval_days": 0}, {"watering_interval_days": -1},
            {"watering_norm_ml": 0}, {"watering_norm_ml": -1},
            {"new_plant": self.new_plant.pk},
            {"type": "correction", "plant": self.plant.pk, "new_plant": self.new_plant.pk},
            {"type": "replacement", "plant": self.plant.pk, "new_plant": self.plant.pk},
        ):
            with self.subTest(fields=fields):
                self._create(expected=400, **fields)
        for missing in ("proposed_species", "problem_description"):
            payload = dict(type="new_species", proposed_species="Name", problem_description="Why")
            payload.pop(missing)
            self._post(self._url(), payload, 400)
        for kind in Request.Type.values:
            for plant in (self.foreign_plant, self.archived_plant, self.closed_plant):
                with self.subTest(kind=kind, plant=plant.pk):
                    self._create(expected=404, type=kind, plant=plant.pk)
        for plant_id in (
            self.foreign_plant.pk, self.archived_plant.pk, self.closed_plant.pk, 999999,
        ):
            self._create(expected=404, type="replacement", plant=self.plant.pk, new_plant=plant_id)
        self._create(expected=404, plant=999999)
        self._create(type="correction", plant=self.plant.pk, proposed_species="")

    def test_watering_cancel_creation_requires_plant_and_returns_type(self):
        """Заявка отмены полива создаётся только с растением, без вида."""
        self._auth(self.student)
        for fields in ({}, {"plant": None}):
            with self.subTest(fields=fields):
                response = self._create(
                    expected=400, type="watering_cancel", proposed_species="", **fields,
                )
                self.assertIn("plant", response.data)

        response = self._create(
            type="watering_cancel", plant=self.plant.pk, proposed_species="",
        )
        self.assertEqual(response.data["type"], "watering_cancel")
        self.assertEqual(response.data["plant"], self.plant.pk)
        item = Request.objects.get(pk=response.data["id"])
        self.assertEqual((item.type, item.plant_id), (Request.Type.WATERING_CANCEL, self.plant.pk))
        self.assertEqual(item.proposed_species, "")

    def test_type_filter_selects_watering_cancel_and_combines_with_status(self):
        """Фильтр списка по типу нужен модулю watering для опроса заявок."""
        cancel = self._request(type="watering_cancel", proposed_species="")
        self._request(type="correction")
        self._auth(self.student)

        response = self.client.get(self._url(), {"type": "watering_cancel"})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual([row["id"] for row in response.data["results"]], [cancel.pk])
        self.assertEqual(response.data["results"][0]["type"], "watering_cancel")

        response = self.client.get(
            self._url(), {"type": "watering_cancel", "status": "pending"},
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual([row["id"] for row in response.data["results"]], [cancel.pk])
        response = self.client.get(self._url(), {"type": "unknown"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("type", response.data)

    def test_watering_cancel_decision_only_changes_request_status(self):
        """Approve/reject фиксируют решение и не изменяют растение или вид."""
        self._auth(self.curator)
        for action in ("approve", "reject"):
            with self.subTest(action=action):
                plant = make_plant(self.school, self.healthy, species=self.species)
                item = self._request(
                    type="watering_cancel", plant=plant, proposed_species="",
                )
                self._decide(item, expected=400, species_id=self.species.pk)
                before = self._state((Plant, Species))
                self._decide(item, action)
                self.assertEqual(self._state((Plant, Species)), before)
                plant.refresh_from_db()
                self.assertFalse(plant.is_archived)
                self.assertEqual(plant.species_id, self.species.pk)

    @override_settings(
        STORAGES={"default": {"BACKEND": "django.core.files.storage.InMemoryStorage"}},
    )
    def test_multipart_photo_is_optional_and_validated(self):
        self._auth(self.student)
        buffer = BytesIO()
        Image.new("RGB", (2, 2)).save(buffer, format="PNG")
        for content, expected in ((buffer.getvalue(), 201), (b"not an image", 400)):
            photo = SimpleUploadedFile("request.png", content, content_type="image/png")
            response = self._post(self._url(), dict(
                type="new_species", proposed_species="Photo species", problem_description="Why",
                photo_file=photo,
            ), expected, format="multipart")
            if expected == 201:
                request = Request.objects.get(pk=response.data["id"])
                with request.photo_file.open("rb") as stored:
                    self.assertEqual(stored.read(), content)

    def test_pending_replacement_uniqueness_includes_archived_requests(self):
        request = self._request(type="replacement")
        self._auth(self.student)
        self._create(expected=400, type="replacement", plant=self.plant.pk)
        request.archive()
        self._create(expected=400, type="replacement", plant=self.plant.pk)
        request.restore()
        self._auth(self.curator)
        self._decide(request, "reject")
        self._auth(self.student)
        self._create(type="replacement", plant=self.plant.pk)

    def test_only_responsible_teacher_or_admin_can_decide(self):
        request = self._request()
        for user, code in ((self.student, 403), (self.teacher, 403), (self.foreign_curator, 404)):
            self._auth(user)
            for action in ("approve", "reject"):
                self._decide(request, action, expected=code)
        School.objects.filter(pk=self.school.pk).update(responsible_teacher=None)
        self._auth(self.teacher)
        for action in ("approve", "reject"):
            self._decide(request, action, expected=403)
        self._auth(self.admin)
        self._decide(request)
        for action in ("approve", "reject"):
            foreign = self._request(school=self.foreign_school, plant=self.foreign_plant)
            self._decide(foreign, action)

    def test_curator_access_revocation_denies_decisions_without_mutation(self):
        request = self._request()
        for obj, field, value in (
            (self.curator_membership, "archived_at", timezone.now()),
            (self.curator_profile, "archived_at", timezone.now()),
            (self.school, "archived_at", timezone.now()),
            (self.curator, "archived_at", timezone.now()),
            (self.curator, "is_active", False), (self.curator, "approved_at", None),
        ):
            with self.subTest(model=type(obj).__name__, field=field):
                original = getattr(obj, field)
                type(obj).objects.filter(pk=obj.pk).update(**{field: value})
                try:
                    self._auth(self.curator)
                    for action in ("approve", "reject"):
                        before = self._state()
                        response = self.client.post(self._url(request, action), {}, format="json")
                        self.assertIn(response.status_code, (403, 404))
                        self.assertEqual(self._state(), before)
                finally:
                    type(obj).objects.filter(pk=obj.pk).update(**{field: original})

    def test_species_approval_selects_reuses_or_creates_and_is_immediately_visible(self):
        for kind, linked, proposed, payload, creates in (
            ("new_species", False, "New unlinked", {}, True),
            ("new_species", True, "New linked", {}, True),
            ("new_species", True, "Ignored", {"species_id": self.selected.pk}, False),
            ("correction", True, "sILVER BIRCH", {}, False),
            ("correction", True, "New correction", {}, True),
            ("correction", True, "", {"species_id": self.selected.pk}, False),
        ):
            with self.subTest(kind=kind, linked=linked, proposed=proposed):
                plant = make_plant(self.school, self.healthy) if linked else None
                request = self._request(type=kind, plant=plant, proposed_species=proposed)
                count, history_count = Species.objects.count(), HistoryEntry.objects.count()
                self._auth(self.curator)
                self._decide(request, **payload)
                species = Species.objects.get(name=proposed) if creates else self.selected
                self.assertEqual(Species.objects.count(), count + int(creates))
                if plant:
                    plant.refresh_from_db()
                    self.assertEqual(plant.species_id, species.pk)
                    entry = HistoryEntry.objects.get(object_type="plant", object_id=plant.pk,
                                                     field="species")
                    self.assertEqual((entry.old_value, entry.new_value), ("", str(species.pk)))
                else:
                    self.assertEqual(HistoryEntry.objects.count(), history_count)
                self._auth(self.student)
                response = self.client.get(reverse("plant-species-list"))
                self.assertEqual(response.status_code, 200)
                self.assertIn(species.pk, {row["id"] for row in response.data["results"]})

    def test_new_species_approval_creates_species_with_transferable_watering_norm(self):
        """Нормы из заявки доходят до Species, и растение сразу принимается модулем полива."""
        plant = make_plant(self.school, self.healthy)
        self._auth(self.student)
        response = self._create(
            type="new_species", plant=plant.pk, proposed_species="Липа мелколистная",
            group_and_form="Дерево, лиственное",
            watering_interval_days=9, watering_norm_ml=11000,
        )
        self.assertEqual(response.data["group_and_form"], "Дерево, лиственное")
        self.assertEqual(response.data["watering_interval_days"], 9)
        self.assertEqual(response.data["watering_norm_ml"], 11000)
        item = Request.objects.get(pk=response.data["id"])

        self._auth(self.curator)
        decision = self._decide(item, reason="Вид подтверждён")
        self.assertEqual(decision.data["decision_reason"], "Вид подтверждён")
        species = Species.objects.get(name="Липа мелколистная")
        self.assertEqual(species.group_and_form, "Дерево, лиственное")
        self.assertEqual(species.watering_interval_days, 9)
        self.assertEqual(species.watering_norm_ml, 11000)
        self.assertEqual(species.watering_time, time(7, 0))
        plant.refresh_from_db()
        self.assertEqual(plant.species_id, species.pk)

        watering = self.client.post(
            f"/api/v1/watering/plants/{plant.pk}/assign-schedule/", {}, format="json",
        )
        self.assertEqual(watering.status_code, 201, watering.data)
        self.assertEqual(watering.data["interval_days"], 9)
        self.assertEqual(watering.data["water_amount_ml"], 11000)

    def test_new_species_approval_fills_seed_aligned_watering_defaults(self):
        """Без явной нормы вид получает консервативную норму из диапазонов seed."""
        cases = (
            ("Кустарник", 7, 4000),
            ("Дерево, лиственное", 10, 12000),
            ("Дерево, хвойное", 14, 10000),
            ("", 10, 12000),
        )
        items = []
        self._auth(self.student)
        for index, (group, _interval, _norm) in enumerate(cases):
            response = self._create(
                proposed_species=f"Вид без нормы {index}", group_and_form=group,
            )
            items.append((Request.objects.get(pk=response.data["id"]), group))

        self._auth(self.curator)
        for (item, group), (_expected_group, interval, norm) in zip(items, cases, strict=True):
            with self.subTest(group=group):
                self._decide(item)
                species = Species.objects.get(name=item.proposed_species)
                self.assertEqual(species.group_and_form, group)
                self.assertEqual(species.watering_interval_days, interval)
                self.assertEqual(species.watering_norm_ml, norm)
                self.assertEqual(species.watering_time, time(7, 0))

    def test_new_species_partial_watering_data_is_completed_from_group_default(self):
        """Частично заполненная заявка не теряет явное значение и дополняется по группе."""
        self._auth(self.student)
        response = self._create(
            proposed_species="Кустарник с частичной нормой", group_and_form="Кустарник",
            watering_norm_ml=5000,
        )
        item = Request.objects.get(pk=response.data["id"])
        self._auth(self.curator)
        self._decide(item)
        species = Species.objects.get(name="Кустарник с частичной нормой")
        self.assertEqual(species.watering_interval_days, 7)
        self.assertEqual(species.watering_norm_ml, 5000)

    def test_existing_species_is_reused_without_overwriting_reference_watering_norms(self):
        """Совпадение имени не должно затирать уже проверенную норму справочника."""
        target = make_plant(self.school, self.healthy)
        self._auth(self.student)
        response = self._create(
            plant=target.pk, proposed_species="  дуб ПУШИСТЫЙ  ", group_and_form="Кустарник",
            watering_interval_days=3, watering_norm_ml=500,
        )
        item = Request.objects.get(pk=response.data["id"])
        species_count = Species.objects.count()

        self._auth(self.curator)
        self._decide(item)
        self.assertEqual(Species.objects.count(), species_count)
        self.species.refresh_from_db()
        self.assertEqual(self.species.watering_interval_days, 14)
        self.assertEqual(self.species.watering_norm_ml, 12000)
        self.assertEqual(self.species.group_and_form, "")
        target.refresh_from_db()
        self.assertEqual(target.species_id, self.species.pk)

    def test_reject_requires_and_stores_decision_reason_in_request_and_history(self):
        """Отклонение без причины запрещено; непустая причина сохраняется для отчётности."""
        self._auth(self.curator)
        item = self._request()
        for payload in ({}, {"reason": ""}, {"reason": " \t "}):
            with self.subTest(payload=payload):
                response = self._post(self._url(item, "reject"), payload, 400)
                self.assertIn("reason", response.data)
                item.refresh_from_db()
                self.assertEqual(item.status, Request.Status.PENDING)
                self.assertEqual(item.decision_reason, "")

        response = self._decide(item, "reject", reason="  Недостаточно данных  ")
        item.refresh_from_db()
        self.assertEqual(item.decision_reason, "Недостаточно данных")
        self.assertEqual(response.data["decision_reason"], "Недостаточно данных")
        entry = HistoryEntry.objects.get(
            object_type="plant", object_id=item.plant_id, field="request_decision_reason",
        )
        self.assertEqual((entry.old_value, entry.new_value), ("", "Недостаточно данных"))
        self.assertEqual(entry.user_id, self.curator.pk)

        unlinked = self._request(type="new_species", plant=None)
        response = self._decide(unlinked, "reject", reason="Вид уже есть")
        unlinked.refresh_from_db()
        self.assertEqual(unlinked.decision_reason, "Вид уже есть")
        self.assertEqual(response.data["decision_reason"], "Вид уже есть")

    def test_approve_reason_is_optional_but_persisted_and_written_to_history(self):
        """Причина одобрения необязательна, но если передана — не теряется."""
        self._auth(self.curator)
        silent_plant = make_plant(self.school, self.healthy)
        silent = self._request(plant=silent_plant)
        response = self._decide(silent)
        silent.refresh_from_db()
        self.assertEqual(silent.decision_reason, "")
        self.assertEqual(response.data["decision_reason"], "")
        self.assertFalse(HistoryEntry.objects.filter(
            object_id=silent_plant.pk, field="request_decision_reason",
        ).exists())

        reasoned_plant = make_plant(self.school, self.healthy)
        reasoned = self._request(plant=reasoned_plant)
        response = self._decide(reasoned, reason="Совпадает с фото")
        reasoned.refresh_from_db()
        self.assertEqual(reasoned.decision_reason, "Совпадает с фото")
        self.assertEqual(response.data["decision_reason"], "Совпадает с фото")
        entry = HistoryEntry.objects.get(
            object_type="plant", object_id=reasoned_plant.pk, field="request_decision_reason",
        )
        self.assertEqual(entry.new_value, "Совпадает с фото")

    def test_error_format_uses_lists_for_fields_and_string_for_detail(self):
        """Query- и body-валидация приводятся к единому DRF-контракту."""
        self._auth(self.student)
        response = self.client.get(self._url(), {"mine": "2"})
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIsInstance(response.data["mine"], list)
        self.assertEqual(response.data["mine"], ["Допустимые значения: 0 или 1."])

        response = self._create(expected=400, type="correction")
        self.assertIsInstance(response.data["plant"], list)
        self.assertEqual(response.data["plant"], ["Укажите растение."])

    def test_correction_history_records_only_actual_species_changes(self):
        self._auth(self.curator)
        for species in (self.species, self.selected):
            request = self._request()
            self._decide(request, species_id=species.pk)
            changes = HistoryEntry.objects.filter(object_id=self.plant.pk, field="species")
            if species == self.species:
                self.assertFalse(changes.exists())
            else:
                entry = changes.get()
                self.assertEqual((entry.old_value, entry.new_value),
                                 (str(self.species.pk), str(self.selected.pk)))
                self.assertEqual(entry.user_id, self.curator.pk)

    def test_invalid_species_approval_and_archived_name_not_reused(self):
        self.selected.archive()
        self._auth(self.curator)
        for kind in ("new_species", "correction"):
            request = self._request(type=kind, proposed_species="")
            for payload in ({}, {"species_id": self.selected.pk}, {"species_id": 999999}):
                self._decide(request, expected=400, **payload)
            self._decide(request, expected=400, species_id=self.species.pk,
                         new_plant=self.new_plant.pk)
        request = self._request(proposed_species=self.selected.name)
        self._decide(request)
        self.plant.refresh_from_db()
        self.assertNotEqual(self.plant.species_id, self.selected.pk)
        self.assertIsNone(self.plant.species.archived_at)

    def test_replacement_archives_old_plant_preserves_publication_and_never_creates_plant(self):
        self._auth(self.curator)
        cases = (("draft", None), ("pending", "request"), ("published", "action"))
        for publication, source in cases:
            plant = make_plant(self.school, self.healthy, publication_status=publication)
            request = self._request(type="replacement", plant=plant,
                                    new_plant=self.new_plant if source == "request" else None)
            payload = {"new_plant": self.new_plant.pk} if source == "action" else {}
            before = self._state((Species,))
            count = Plant.objects.count()
            with patch.object(
                BaseModel, "archive", autospec=True, side_effect=BaseModel.archive,
            ) as fn:
                self._decide(request, **payload)
            fn.assert_called_once()
            self.assertEqual(fn.call_args.args[0].pk, plant.pk)
            plant.refresh_from_db()
            self.assertTrue(plant.is_archived)
            self.assertEqual(plant.status_id, self.replacement_status.pk)
            self.assertEqual(plant.publication_status, publication)
            self.assertEqual(request.new_plant_id, self.new_plant.pk if source else None)
            self.assertEqual(Plant.objects.count(), count)
            self.assertEqual(self._state((Species,)), before)
            entries = {row.field: row for row in HistoryEntry.objects.filter(object_id=plant.pk)}
            self.assertEqual(set(entries), {"request_status", "status", "archived_at"})
            self.assertEqual((entries["status"].old_value, entries["status"].new_value),
                             (str(self.healthy.pk), str(self.replacement_status.pk)))
            self.assertEqual(entries["archived_at"].old_value, "")
            self.assertEqual(parse_datetime(entries["archived_at"].new_value), plant.archived_at)
            self._auth(self.student)
            self._create(expected=404, type="replacement", plant=plant.pk)
            self._auth(self.curator)

    def test_replacement_validation_and_missing_status_are_atomic(self):
        self._auth(self.curator)
        request = self._request(type="replacement")
        for plant, code in ((self.plant, 400), (self.foreign_plant, 404),
                            (self.archived_plant, 404), (self.closed_plant, 404)):
            self._decide(request, expected=code, new_plant=plant.pk)
        self._decide(request, expected=404, new_plant=999999)
        self.replacement_status.delete()
        self._decide(request, expected=400, new_plant=self.new_plant.pk)

    def test_rejection_does_not_change_plants_or_species_and_repeat_decisions_are_400(self):
        self._auth(self.curator)
        for kind in Request.Type.values:
            for action in ("approve", "reject"):
                plant = make_plant(self.school, self.healthy, species=self.species)
                request = self._request(type=kind, plant=plant)
                before = self._state((Plant, Species))
                self._decide(request, action)
                if action == "reject":
                    self.assertEqual(self._state((Plant, Species)), before)
                    self.assertEqual(HistoryEntry.objects.filter(object_id=plant.pk).count(), 2)
                for repeat in ("approve", "reject"):
                    self._decide(request, repeat, expected=400)
        history = self.client.get(reverse("plants-history", args=[plant.pk]))
        self.assertEqual(history.status_code, 200)
        for user in (self.student, self.curator):
            self.assertNotIn(user.username, json.dumps(history.data))
        for kind in Request.Type.values:
            request = self._request(type=kind, plant=self.archived_plant)
            self._decide(request, expected=400)
            self._decide(request, "reject")
        count = HistoryEntry.objects.count()
        self._decide(self._request(type="new_species", plant=None), "reject")
        self.assertEqual(HistoryEntry.objects.count(), count)

    def test_unicode_species_reuse_and_database_uniqueness(self):
        """Разный регистр русского названия не создаёт новый активный вид."""
        self._auth(self.curator)
        for name in ("  ДУБ ПУШИСТЫЙ  ", "дуб пушистый"):
            item = self._request(type="new_species", proposed_species=name, plant=None)
            count = Species.objects.count()
            self._decide(item)
            self.assertEqual(Species.objects.count(), count)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Species.objects.create(name="ДУБ ПУШИСТЫЙ")
        self.species.name = "Дуб обновлённый"
        self.species.save(update_fields=["name"])
        self.species.refresh_from_db()
        self.assertEqual(self.species.name_key, "дуб обновлённый")

    def test_seed_reuses_normalized_species_name(self):
        """Seed обновляет вид другого регистра без дубля и не меняет его ID."""
        self.species.name = "дуб пушистый"
        self.species.save(update_fields=["name"])
        call_command("seed_plants_reference")
        self.species.refresh_from_db()
        self.assertEqual(self.species.name, "Дуб пушистый")
        self.assertEqual(Species.objects.filter(name_key="дуб пушистый").count(), 1)

    def test_name_key_backfill_preserves_rows_and_rejects_ambiguous_active_names(self):
        """Миграция заполняет ключи без потери данных и останавливается на активных дублях."""
        migration = import_module("apps.plants.migrations.0004_species_name_key")
        Species.objects.filter(pk=self.species.pk).update(name_key="legacy-key")
        before = list(Species.objects.order_by("pk").values_list("id", "name", "archived_at"))
        migration.populate_name_keys(apps, SimpleNamespace(connection=connection))
        self.species.refresh_from_db()
        self.assertEqual(self.species.name_key, self.species.name.casefold())
        self.assertEqual(
            list(Species.objects.order_by("pk").values_list("id", "name", "archived_at")), before,
        )
        Species.objects.filter(pk=self.selected.pk).update(name="ДУБ ПУШИСТЫЙ")
        before = self._state((Species,))
        with self.assertRaisesRegex(RuntimeError, "Дубли активных видов"), transaction.atomic():
            migration.populate_name_keys(apps, SimpleNamespace(connection=connection))
        self.assertEqual(self._state((Species,)), before)
        self.selected.archive()
        migration.populate_name_keys(apps, SimpleNamespace(connection=connection))
        self.selected.refresh_from_db()
        self.assertEqual(self.selected.name_key, self.species.name_key)

    def test_replacement_constraint_guards_non_api_writes(self):
        """Ограничение БД блокирует дубль замены даже при обходе clean()."""
        item = self._request(type="replacement")
        item.archive()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self._request(type="replacement")

    def test_replacement_creation_and_approval_lock_plants_in_primary_key_order(self):
        """Ссылки замены блокируются одним порядком независимо от направления замены."""
        captured = []
        original = QuerySet.select_for_update

        def capture(queryset, *args, **kwargs):
            if queryset.model is Plant:
                captured.append(queryset.query.order_by)
            return original(queryset, *args, **kwargs)

        self._auth(self.student)
        with patch.object(QuerySet, "select_for_update", capture):
            response = self._create(
                type="replacement", plant=self.new_plant.pk, new_plant=self.plant.pk,
            )
            item = Request.objects.get(pk=response.data["id"])
            self._auth(self.curator)
            self._decide(item)
        self.assertEqual(captured, [("pk",), ("pk",)])

    def test_archived_replacement_target_requires_reselection(self):
        """Архивное новое растение требует выбора действующей замены при одобрении."""
        item = self._request(type="replacement", new_plant=self.new_plant)
        self.new_plant.archive()
        self._auth(self.curator)
        self._decide(item, expected=400)
        replacement = make_plant(self.school, self.healthy)
        self._decide(item, new_plant=replacement.pk)
        item.refresh_from_db()
        self.assertEqual(item.new_plant_id, replacement.pk)

    def test_decision_and_all_effects_roll_back_after_history_writes_then_fails(self):
        self._auth(self.curator)
        original = HistoryEntry.save

        def save_then_fail(entry, *args, **kwargs):
            original(entry, *args, **kwargs)
            if entry.field == "request_status":
                raise RuntimeError("History write failed")

        for kind, action in (("new_species", "approve"), ("correction", "approve"),
                             ("replacement", "approve"), ("correction", "reject")):
            with self.subTest(kind=kind, action=action):
                request = self._request(type=kind)
                before = self._state()
                with patch.object(HistoryEntry, "save", autospec=True, side_effect=save_then_fail):
                    with self.assertRaisesMessage(RuntimeError, "History write failed"):
                        payload = {"reason": "Не подходит"} if action == "reject" else {}
                        self.client.post(self._url(request, action), payload, format="json")
                self.assertEqual(self._state(), before)
