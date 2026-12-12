from datetime import timedelta

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status as http_status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import (
    ClassMembership,
    School,
    SchoolClass,
    SchoolMembership,
    StudentProfile,
    TeacherProfile,
    User,
)

from .models import HistoryEntry, Phenophase, Photo, Plant, Project, Request, Species, Status

PASSWORD = "strong-pass-123"


def make_admin(code="A0001"):
    return User.objects.create_user(username=code, password=PASSWORD, role=User.Role.ADMIN)


def make_teacher(code, school=None, **fields):
    """Учитель с профилем и (опционально) закреплением за школой."""
    user = User.objects.create_user(
        username=code, password=PASSWORD, role=User.Role.TEACHER, **fields
    )
    profile = TeacherProfile.objects.create(user=user)
    if school is not None:
        SchoolMembership.objects.create(teacher=profile, school=school)
    return user


def approve(user, moderator):
    user.approve(moderator)
    user.refresh_from_db()


def make_student(code, school_class=None):
    """Ученик с профилем и (опционально) привязкой к классу."""
    user = User.objects.create_user(username=code, password=PASSWORD, role=User.Role.STUDENT)
    profile = StudentProfile.objects.create(user=user)
    if school_class is not None:
        ClassMembership.objects.create(student=profile, school_class=school_class)
    return user


def expired_auth_headers(user):
    """Authorization-заголовок с реально просроченным access JWT."""
    token = AccessToken.for_user(user)
    token.set_exp(lifetime=timedelta(seconds=-1))
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


def make_reference():
    """Минимальные справочники для тестов карточек."""
    healthy = Status.objects.create(name="Здоровое", color="#4caf50", order=1)
    needs_care = Status.objects.create(name="Нужен уход", color="#fdd835", order=2)
    species = Species.objects.create(
        name="Дуб пушистый",
        latin_name="Quercus pubescens",
        watering_interval_days=14,
        watering_norm_ml=12000,
    )
    phenophase = Phenophase.objects.create(name="Рост", order=2)
    return healthy, needs_care, species, phenophase


def make_plant(school, status_obj, **fields):
    defaults = {
        "name": "Дуб у спортзала",
        "place_description": "Справа от входа в спортзал",
        "planting_date": timezone.now(),
        "latitude": 44.72,
        "longitude": 37.77,
    }
    defaults.update(fields)
    return Plant.objects.create(school=school, status=status_obj, **defaults)


class SeedPlantsReferenceTests(TestCase):
    def test_seeds_reference_and_is_idempotent(self):
        """Seed заполняет статусы, фенофазы и виды; повтор — без дублей."""
        call_command("seed_plants_reference")
        call_command("seed_plants_reference")

        self.assertEqual(Status.objects.count(), 3)
        healthy = Status.objects.get(name="Здоровое")
        self.assertEqual(healthy.color, "#4caf50")
        self.assertEqual(Status.objects.get(name="Нужен уход").color, "#fdd835")
        self.assertEqual(Status.objects.get(name="Требуется замена").color, "#e53935")
        self.assertEqual(
            list(Status.objects.order_by("order").values_list("name", flat=True)),
            ["Здоровое", "Нужен уход", "Требуется замена"],
        )

        self.assertEqual(Phenophase.objects.count(), 5)
        self.assertEqual(
            list(Phenophase.objects.order_by("order").values_list("name", flat=True)),
            ["Всходы", "Рост", "Цветение", "Плодоношение", "Покой"],
        )

        self.assertGreaterEqual(Species.objects.count(), 20)
        oak = Species.objects.get(name="Дуб пушистый")
        self.assertEqual(oak.latin_name, "Quercus pubescens")
        self.assertEqual(oak.watering_interval_days, 14)
        self.assertIsNotNone(oak.watering_time)
        # Идемпотентность: ни одной пары дублей по названию
        for model, names in (
            (Species, [s["name"] for s in Species.objects.values("name")]),
            (Status, [s["name"] for s in Status.objects.values("name")]),
            (Phenophase, [p["name"] for p in Phenophase.objects.values("name")]),
        ):
            self.assertEqual(len(names), len(set(names)), model.__name__)

    def test_seed_sets_and_updates_watering_norm_ml(self):
        """Seed проставляет объём полива и обновляет его при повторном запуске."""
        call_command("seed_plants_reference")

        self.assertFalse(Species.objects.filter(watering_norm_ml__isnull=True).exists())
        self.assertEqual(Species.objects.get(name="Дуб пушистый").watering_norm_ml, 12000)
        self.assertEqual(Species.objects.get(name="Сирень обыкновенная").watering_norm_ml, 4000)

        oak = Species.objects.get(name="Дуб пушистый")
        oak.watering_norm_ml = None
        oak.save(update_fields=["watering_norm_ml"])

        call_command("seed_plants_reference")
        oak.refresh_from_db()
        self.assertEqual(oak.watering_norm_ml, 12000)


class PlantModelTests(TestCase):
    def setUp(self):
        self.admin = make_admin()
        self.school = School.objects.create(name="Школа №1")
        self.healthy, _, self.species, self.phenophase = make_reference()

    def test_photo_requires_plant_or_project(self):
        """Фото без привязки к растению/проекту не валидно (clean)."""
        user = User.objects.create_user(username="T0009", password=PASSWORD)
        photo = Photo(author=user, file="plants/photos/x.jpg")
        with self.assertRaises(ValidationError):
            photo.full_clean()

        plant = make_plant(self.school, self.healthy)
        photo.plant = plant
        photo.full_clean()  # с привязкой — валидно

    def test_single_pending_replacement_request_per_plant(self):
        """У растения не более одной открытой заявки на замену (clean)."""
        user = User.objects.create_user(username="T0009", password=PASSWORD)
        plant = make_plant(self.school, self.healthy)
        first = Request.objects.create(
            type=Request.Type.REPLACEMENT,
            school=self.school,
            plant=plant,
            problem_description="Растение засохло",
            author=user,
        )
        first.full_clean()

        second = Request(
            type=Request.Type.REPLACEMENT,
            school=self.school,
            plant=plant,
            problem_description="И правда засохло",
            author=user,
        )
        with self.assertRaises(ValidationError):
            second.full_clean()

        # Отклонённая/одобренная заявка не блокирует новую
        first.status = Request.Status.REJECTED
        first.save()
        second.full_clean()

    def test_watering_cancel_request_requires_plant_in_clean(self):
        """Заявка на отмену полива обязана ссылаться на растение (clean)."""
        user = User.objects.create_user(username="T0010", password=PASSWORD)
        request = Request(
            type=Request.Type.WATERING_CANCEL,
            school=self.school,
            problem_description="Полив отмечен ошибочно",
            author=user,
        )
        with self.assertRaises(ValidationError) as caught:
            request.full_clean()
        self.assertIn("plant", caught.exception.message_dict)

        request.plant = make_plant(self.school, self.healthy)
        request.full_clean()

    def test_plant_archive_and_restore(self):
        """Растение архивируется, а не удаляется."""
        plant = make_plant(self.school, self.healthy)
        plant.archive()
        plant.refresh_from_db()
        self.assertTrue(plant.is_archived)
        plant.restore()
        plant.refresh_from_db()
        self.assertFalse(plant.is_archived)

    def test_history_entry_logical_link(self):
        """Запись истории хранит логическую связь (тип + id), не FK."""
        user = User.objects.create_user(username="T0009", password=PASSWORD)
        plant = make_plant(self.school, self.healthy)
        entry = HistoryEntry.objects.create(
            object_type=HistoryEntry.ObjectType.PLANT,
            object_id=plant.pk,
            field="publication_status",
            old_value="draft",
            new_value="pending",
            user=user,
        )
        self.assertEqual(entry.object_id, plant.pk)
        self.assertEqual(entry.get_object_type_display(), "Растение")


class PlantsApiTests(APITestCase):
    """CRUD /api/v1/plants/ и изоляция по школе."""

    def setUp(self):
        self.admin = make_admin()
        self.school1 = School.objects.create(name="Школа №1")
        self.school2 = School.objects.create(name="Школа №2")
        self.teacher = make_teacher("T0001", school=self.school1)
        approve(self.teacher, self.admin)
        self.outsider = make_teacher("T0003", school=self.school2)
        approve(self.outsider, self.admin)
        self.no_school_teacher = make_teacher("T0004")
        approve(self.no_school_teacher, self.admin)
        self.class_7a = SchoolClass.objects.create(school=self.school1, name="7А")
        self.student = make_student("S0001", school_class=self.class_7a)

        self.healthy, self.needs_care, self.species, self.phenophase = make_reference()
        self.project1 = Project.objects.create(
            school=self.school1,
            name="Аллея выпускников",
            start_date=timezone.now(),
            end_date=timezone.now(),
        )
        self.project2 = Project.objects.create(
            school=self.school2,
            name="Чужой проект",
            start_date=timezone.now(),
            end_date=timezone.now(),
        )
        self.plant1 = make_plant(self.school1, self.healthy, species=self.species)
        self.plant2 = make_plant(self.school2, self.healthy, name="Чужой клён")

    def _auth(self, user, password=PASSWORD):
        response = self.client.post(
            reverse("token_obtain_pair"), {"username": user.username, "password": password},
            format="json",
        )
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        return {"HTTP_AUTHORIZATION": f"Bearer {response.data['access']}"}

    def _plant_payload(self, **overrides):
        payload = {
            "name": "Клён у стадиона",
            "place_description": "У западной трибуны",
            "planting_date": "2026-12-07T10:00:00Z",
            "latitude": 44.723,
            "longitude": 37.768,
        }
        payload.update(overrides)
        return payload

    def test_anonymous_list_hides_drafts(self):
        """Публичная выдача не раскрывает черновики школ."""
        response = self.client.get(reverse("plants-list"))
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 0)

    def test_create_sets_school_from_profile_and_default_status(self):
        """Школа подставляется из профиля; статус по умолчанию — первый по порядку."""
        response = self.client.post(
            reverse("plants-list"), self._plant_payload(), format="json",
            **self._auth(self.teacher),
        )
        self.assertEqual(response.status_code, http_status.HTTP_201_CREATED)
        self.assertEqual(response.data["school"], {"id": self.school1.pk, "name": "Школа №1"})
        self.assertEqual(response.data["status"]["name"], "Здоровое")
        self.assertEqual(response.data["status"]["color"], "#4caf50")
        self.assertEqual(response.data["publication_status"], "draft")
        self.assertTrue(response.data["use_weather_forecast"])
        plant = Plant.objects.get(pk=response.data["id"])
        self.assertEqual(plant.school, self.school1)
        self.assertEqual(plant.status, self.healthy)
        self.assertIsNone(plant.species)

    def test_create_with_linked_objects_returns_nested(self):
        """Вид/фенофаза/проект передаются id, в ответе — вложенные объекты."""
        response = self.client.post(
            reverse("plants-list"),
            self._plant_payload(
                species_id=self.species.pk,
                status_id=self.needs_care.pk,
                phenophase_id=self.phenophase.pk,
                project_id=self.project1.pk,
                soil_type="чернозём",
                soil_moisture_target_percent=60,
                use_weather_forecast=False,
            ),
            format="json",
            **self._auth(self.teacher),
        )
        self.assertEqual(response.status_code, http_status.HTTP_201_CREATED)
        self.assertEqual(response.data["species"]["name"], "Дуб пушистый")
        self.assertEqual(response.data["species"]["watering_interval_days"], 14)
        self.assertEqual(response.data["status"]["name"], "Нужен уход")
        self.assertEqual(response.data["phenophase"]["name"], "Рост")
        self.assertEqual(
            response.data["project"], {"id": self.project1.pk, "name": "Аллея выпускников"}
        )
        self.assertEqual(response.data["soil_type"], "чернозём")
        self.assertEqual(response.data["soil_moisture_target_percent"], 60)
        self.assertFalse(response.data["use_weather_forecast"])

    def test_is_outdoor_defaults_true_and_is_writable(self):
        """is_outdoor по умолчанию True, принимается при создании и обновлении."""
        response = self.client.post(
            reverse("plants-list"), self._plant_payload(), format="json",
            **self._auth(self.teacher),
        )
        self.assertEqual(response.status_code, http_status.HTTP_201_CREATED)
        self.assertTrue(response.data["is_outdoor"])
        plant = Plant.objects.get(pk=response.data["id"])
        self.assertTrue(plant.is_outdoor)

        response = self.client.patch(
            reverse("plants-detail", args=[plant.pk]), {"is_outdoor": False}, format="json",
            **self._auth(self.teacher),
        )
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        self.assertFalse(response.data["is_outdoor"])
        plant.refresh_from_db()
        self.assertFalse(plant.is_outdoor)

        response = self.client.post(
            reverse("plants-list"), self._plant_payload(is_outdoor=False), format="json",
            **self._auth(self.teacher),
        )
        self.assertEqual(response.status_code, http_status.HTTP_201_CREATED)
        self.assertFalse(response.data["is_outdoor"])
        self.assertFalse(Plant.objects.get(pk=response.data["id"]).is_outdoor)

    def test_create_by_student_uses_class_school(self):
        """Школа карточки ученика — школа его класса."""
        response = self.client.post(
            reverse("plants-list"), self._plant_payload(), format="json",
            **self._auth(self.student),
        )
        self.assertEqual(response.status_code, http_status.HTTP_201_CREATED)
        self.assertEqual(response.data["school"]["id"], self.school1.pk)

    def test_create_without_school_rejected(self):
        """Пользователь без закрепления за школой карточку создать не может."""
        response = self.client.post(
            reverse("plants-list"), self._plant_payload(), format="json",
            **self._auth(self.no_school_teacher),
        )
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)

    def test_create_project_of_other_school_rejected(self):
        """Проект привязывается только внутри своей школы."""
        response = self.client.post(
            reverse("plants-list"),
            self._plant_payload(project_id=self.project2.pk),
            format="json",
            **self._auth(self.teacher),
        )
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        self.assertIn("project_id", response.data)

    def test_list_isolated_by_school(self):
        """Учитель видит растения только своей школы, администратор — все."""
        response = self.client.get(reverse("plants-list"), **self._auth(self.teacher))
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["name"], "Дуб у спортзала")

        response = self.client.get(reverse("plants-list"), **self._auth(self.outsider))
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["name"], "Чужой клён")

        response = self.client.get(reverse("plants-list"), **self._auth(self.admin))
        self.assertEqual(response.data["count"], 2)

    def test_list_search_filters_by_plant_and_species_name(self):
        """`?search=` на карточках ищет по названию растения и названию вида."""
        lilac_species = Species.objects.create(name="Сирень обыкновенная")
        lilac = make_plant(
            self.school1, self.healthy, name="Куст у забора", species=lilac_species,
        )
        maple = make_plant(self.school1, self.healthy, name="Клён у ворот")
        headers = self._auth(self.teacher)

        response = self.client.get(reverse("plants-list"), {"search": "Куст у"}, **headers)
        self.assertEqual(response.status_code, http_status.HTTP_200_OK, response.data)
        self.assertEqual({row["id"] for row in response.data["results"]}, {lilac.pk})

        response = self.client.get(reverse("plants-list"), {"search": "Сирень"}, **headers)
        self.assertEqual(response.status_code, http_status.HTTP_200_OK, response.data)
        self.assertEqual({row["id"] for row in response.data["results"]}, {lilac.pk})

        response = self.client.get(reverse("plants-list"), {"search": "Клён"}, **headers)
        self.assertEqual(response.status_code, http_status.HTTP_200_OK, response.data)
        self.assertEqual({row["id"] for row in response.data["results"]}, {maple.pk})

    def test_retrieve_other_school_plant_not_found(self):
        """Чужая карточка недоступна (404 — queryset отфильтрован по школе)."""
        response = self.client.get(
            reverse("plants-detail", args=[self.plant1.pk]), **self._auth(self.outsider)
        )
        self.assertEqual(response.status_code, http_status.HTTP_404_NOT_FOUND)
        response = self.client.get(
            reverse("plants-detail", args=[self.plant1.pk]), **self._auth(self.teacher)
        )
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        self.assertEqual(response.data["species"]["name"], "Дуб пушистый")

    def test_update_own_plant(self):
        """Своя карточка редактируется; проекции полива/удобрения — read-only."""
        response = self.client.patch(
            reverse("plants-detail", args=[self.plant1.pk]),
            {
                "name": "Дуб у спортзала (обновлён)",
                "status_id": self.needs_care.pk,
                "last_watering_at": "2026-12-07T10:00:00Z",
                "school": self.school2.pk,
            },
            format="json",
            **self._auth(self.teacher),
        )
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        self.plant1.refresh_from_db()
        self.assertEqual(self.plant1.name, "Дуб у спортзала (обновлён)")
        self.assertEqual(self.plant1.status, self.needs_care)
        # Проекция полива и школа вручную не редактируются
        self.assertIsNone(self.plant1.last_watering_at)
        self.assertEqual(self.plant1.school, self.school1)

    def test_update_other_school_plant_not_found(self):
        response = self.client.patch(
            reverse("plants-detail", args=[self.plant1.pk]),
            {"name": "Взлом"},
            format="json",
            **self._auth(self.outsider),
        )
        self.assertEqual(response.status_code, http_status.HTTP_404_NOT_FOUND)
        self.plant1.refresh_from_db()
        self.assertEqual(self.plant1.name, "Дуб у спортзала")

    def test_delete_not_allowed(self):
        """Физического удаления нет — архивация отдельным действием (не в этом PR)."""
        response = self.client.delete(
            reverse("plants-detail", args=[self.plant1.pk]), **self._auth(self.teacher)
        )
        self.assertEqual(response.status_code, http_status.HTTP_405_METHOD_NOT_ALLOWED)
        self.assertTrue(Plant.objects.filter(pk=self.plant1.pk).exists())

    def test_archived_plant_hidden(self):
        """Заархивированное растение не видно в списке и недоступно."""
        self.plant1.archive()
        response = self.client.get(reverse("plants-list"), **self._auth(self.teacher))
        self.assertEqual(response.data["count"], 0)
        response = self.client.get(
            reverse("plants-detail", args=[self.plant1.pk]), **self._auth(self.teacher)
        )
        self.assertEqual(response.status_code, http_status.HTTP_404_NOT_FOUND)

    def test_responsible_user_nullable_by_default(self):
        """Без привязки responsible_user — NULL (привязка опциональна)."""
        response = self.client.post(
            reverse("plants-list"), self._plant_payload(), format="json",
            **self._auth(self.teacher),
        )
        self.assertEqual(response.status_code, http_status.HTTP_201_CREATED)
        self.assertIsNone(response.data["responsible_user"])
        plant = Plant.objects.get(pk=response.data["id"])
        self.assertIsNone(plant.responsible_user)

    def test_responsible_user_assign_update_and_clear(self):
        """Ответственный ученик назначается id, возвращается вложенным, снимается null."""
        response = self.client.post(
            reverse("plants-list"),
            self._plant_payload(responsible_user_id=self.student.pk),
            format="json",
            **self._auth(self.teacher),
        )
        self.assertEqual(response.status_code, http_status.HTTP_201_CREATED)
        self.assertEqual(
            response.data["responsible_user"],
            {"user_id": self.student.pk, "username": "S0001", "name": None},
        )
        plant_id = response.data["id"]

        response = self.client.patch(
            reverse("plants-detail", args=[plant_id]),
            {"responsible_user_id": None},
            format="json",
            **self._auth(self.teacher),
        )
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        self.assertIsNone(response.data["responsible_user"])
        plant = Plant.objects.get(pk=plant_id)
        self.assertIsNone(plant.responsible_user)

    def test_create_validation_errors(self):
        """Обязательные поля карточки: название, место, дата посадки, геометка."""
        response = self.client.post(
            reverse("plants-list"), {"name": "Неполная"}, format="json",
            **self._auth(self.teacher),
        )
        self.assertEqual(response.status_code, http_status.HTTP_400_BAD_REQUEST)
        for field in ("place_description", "planting_date", "latitude", "longitude"):
            self.assertIn(field, response.data)


class ReferenceApiTests(APITestCase):
    """Read-only справочники: виды, статусы состояния, фенофазы."""

    def setUp(self):
        self.admin = make_admin()
        self.school = School.objects.create(name="Школа №1")
        self.teacher = make_teacher("T0001", school=self.school)
        approve(self.teacher, self.admin)
        self.healthy, _, self.species, self.phenophase = make_reference()

    def _auth(self, user, password=PASSWORD):
        response = self.client.post(
            reverse("token_obtain_pair"), {"username": user.username, "password": password},
            format="json",
        )
        return {"HTTP_AUTHORIZATION": f"Bearer {response.data['access']}"}

    def test_species_list(self):
        response = self.client.get(reverse("plant-species-list"), **self._auth(self.teacher))
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["name"], "Дуб пушистый")
        self.assertEqual(response.data["results"][0]["watering_interval_days"], 14)
        self.assertEqual(response.data["results"][0]["watering_norm_ml"], 12000)

    def test_species_search_filters_by_name_and_latin_name(self):
        """`?search=` справочника видов не игнорируется."""
        lilac = Species.objects.create(name="Сирень обыкновенная", latin_name="Syringa vulgaris")
        headers = self._auth(self.teacher)

        response = self.client.get(reverse("plant-species-list"), {"search": "Сирень"}, **headers)
        self.assertEqual(response.status_code, http_status.HTTP_200_OK, response.data)
        self.assertEqual([row["id"] for row in response.data["results"]], [lilac.pk])

        response = self.client.get(reverse("plant-species-list"), {"search": "Quercus"}, **headers)
        self.assertEqual(response.status_code, http_status.HTTP_200_OK, response.data)
        self.assertEqual([row["id"] for row in response.data["results"]], [self.species.pk])

        response = self.client.get(
            reverse("plant-species-list"), {"search": "Нет такого"}, **headers,
        )
        self.assertEqual(response.status_code, http_status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["results"], [])

    def test_statuses_and_phenophases_list(self):
        response = self.client.get(reverse("plant-statuses-list"), **self._auth(self.teacher))
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        self.assertEqual(response.data["results"][0]["color"], "#4caf50")
        response = self.client.get(reverse("plant-phenophases-list"), **self._auth(self.teacher))
        self.assertEqual(response.status_code, http_status.HTTP_200_OK)
        self.assertEqual(response.data["results"][0]["name"], "Рост")

    def test_reference_is_read_only(self):
        response = self.client.post(
            reverse("plant-species-list"), {"name": "Баобаб"}, format="json",
            **self._auth(self.teacher),
        )
        self.assertEqual(response.status_code, http_status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_reference_requires_authentication(self):
        response = self.client.get(reverse("plant-species-list"))
        self.assertEqual(response.status_code, http_status.HTTP_401_UNAUTHORIZED)

    def test_seeded_reference_visible_over_api(self):
        """Справочники после seed доступны через API."""
        call_command("seed_plants_reference")
        response = self.client.get(reverse("plant-species-list"), **self._auth(self.teacher))
        self.assertGreaterEqual(response.data["count"], 20)
        response = self.client.get(reverse("plant-statuses-list"), **self._auth(self.teacher))
        names = [s["name"] for s in response.data["results"]]
        self.assertIn("Требуется замена", names)
