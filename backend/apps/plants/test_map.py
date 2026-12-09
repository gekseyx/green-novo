from django.conf import settings
from django.urls import include, path, reverse
from drf_spectacular.generators import SchemaGenerator
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import School, SchoolClass

from .models import Photo, PublicationStatus
from .tests import approve, make_admin, make_plant, make_reference, make_student, make_teacher


class PublicMapTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()
        cls.school = School.objects.create(name="Школа №1")
        cls.other_school = School.objects.create(name="Школа №2")
        cls.teacher = make_teacher("T0001", cls.school)
        approve(cls.teacher, cls.admin)
        cls.outsider = make_teacher("T0002", cls.other_school)
        approve(cls.outsider, cls.admin)
        school_class = SchoolClass.objects.create(school=cls.school, name="7А")
        cls.student = make_student("S0001", school_class)
        cls.healthy, _, cls.species, _ = make_reference()
        cls.public = make_plant(
            cls.school, cls.healthy, species=cls.species, responsible_user=cls.student,
            publication_status=PublicationStatus.PUBLISHED,
        )
        cls.unknown = make_plant(
            cls.other_school, cls.healthy, publication_status=PublicationStatus.PUBLISHED,
        )
        cls.draft = make_plant(cls.school, cls.healthy)
        cls.pending = make_plant(
            cls.school, cls.healthy, publication_status=PublicationStatus.PENDING,
        )
        cls.archived = make_plant(
            cls.school, cls.healthy, publication_status=PublicationStatus.PUBLISHED,
        )
        cls.archived.archive()
        archived_school = School.objects.create(name="Архивная школа")
        cls.hidden_school_plant = make_plant(
            archived_school, cls.healthy, publication_status=PublicationStatus.PUBLISHED,
        )
        archived_school.archive()
        # File names only: no generated media or unsafe photo should reach the response.
        Photo.objects.create(
            plant=cls.public, author=cls.student, file="plants/photos/private-child.jpg",
            thumbnail="plants/photos/thumbnails/private-child.jpg",
            has_children=True, consent=False,
        )

    def test_public_allowlist_and_single_query(self):
        with self.assertNumQueries(1):
            response = self.client.get(reverse("plants-map"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [
            {
                "id": self.public.pk, "name": self.public.name,
                "latitude": self.public.latitude, "longitude": self.public.longitude,
                "status": {"name": self.healthy.name, "color": self.healthy.color},
                "species": {"name": self.species.name}, "school": {"name": self.school.name},
            },
            {
                "id": self.unknown.pk, "name": self.unknown.name,
                "latitude": self.unknown.latitude, "longitude": self.unknown.longitude,
                "status": {"name": self.healthy.name, "color": self.healthy.color},
                "species": None, "school": {"name": self.other_school.name},
            },
        ])

    def test_all_jwt_roles_and_filters_have_identical_public_result(self):
        url = reverse("plants-map")
        expected = self.client.get(url).json()
        for user in (self.admin, self.teacher, self.outsider, self.student):
            with self.subTest(role=user.role, user=user.username):
                response = self.client.get(
                    url, {"public": "0", "publication_status": "draft", "include_archived": "1",
                          "page": "999", "page_size": "1"},
                    HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(user)}",
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), expected)
        # Public map does not depend on a session, even an expired/malformed JWT.
        response = self.client.get(url, HTTP_AUTHORIZATION="Bearer expired")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), expected)

    def test_unpaginated_beyond_default_page_size(self):
        count = settings.REST_FRAMEWORK["PAGE_SIZE"] + 3
        for index in range(count):
            make_plant(
                self.school, self.healthy, name=f"Дерево {index}",
                publication_status=PublicationStatus.PUBLISHED,
            )
        response = self.client.get(reverse("plants-map"), {"page_size": 1, "page": 2})
        self.assertEqual(response.status_code, 200)
        self.assertIsInstance(response.json(), list)
        self.assertEqual(len(response.json()), count + 2)

    def test_empty_result_and_read_only(self):
        self.public.archive()
        self.unknown.archive()
        self.assertEqual(self.client.get(reverse("plants-map")).json(), [])
        self.assertEqual(self.client.post(reverse("plants-map"), {}).status_code, 405)

    def test_private_details_remain_404_in_public_mode(self):
        admin_headers = {"HTTP_AUTHORIZATION": f"Bearer {AccessToken.for_user(self.admin)}"}
        for plant in (self.draft, self.pending, self.archived, self.hidden_school_plant):
            for headers in ({}, admin_headers):
                with self.subTest(plant=plant.pk, authenticated=bool(headers)):
                    response = self.client.get(
                        reverse("plants-detail", args=[plant.pk]), {"public": 1}, **headers,
                    )
                    self.assertEqual(response.status_code, 404)

    def test_schema_declares_public_array(self):
        schema = SchemaGenerator(
            patterns=[path("api/v1/plants/", include("apps.plants.urls"))],
        ).get_schema(request=None, public=True)
        operation = schema["paths"]["/api/v1/plants/map/"]["get"]
        response = operation["responses"]["200"]["content"]["application/json"]["schema"]
        self.assertEqual(response["type"], "array")
        self.assertEqual(response["items"]["$ref"], "#/components/schemas/PublicMapPlant")
        self.assertEqual(operation.get("security"), [{}])
