from datetime import timedelta
from io import BytesIO
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import Resolver404, resolve
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from PIL import Image
from rest_framework.test import APITestCase

from apps.accounts.models import ClassMembership, School, SchoolClass, SchoolMembership, User

from .models import Photo, Project
from .tests import (
    approve,
    expired_auth_headers,
    make_admin,
    make_plant,
    make_reference,
    make_student,
    make_teacher,
)


@override_settings(
    STORAGES={"default": {"BACKEND": "django.core.files.storage.InMemoryStorage"}},
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
)
class PlantPhotosApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin("A0300")
        cls.school = School.objects.create(name="Школа фотографий")
        cls.foreign_school = School.objects.create(name="Другая школа фотографий")
        cls.teacher = make_teacher("T0300", cls.school)
        cls.outsider = make_teacher("T0301", cls.foreign_school)
        for user in (cls.teacher, cls.outsider):
            approve(user, cls.admin)
        cls.school_class = SchoolClass.objects.create(school=cls.school, name="7Ф")
        cls.student = make_student("S0300", cls.school_class)
        foreign_class = SchoolClass.objects.create(school=cls.foreign_school, name="7Ф")
        cls.foreign_student = make_student("S0301", foreign_class)
        cls.healthy, _, _, _ = make_reference()
        cls.plant = make_plant(cls.school, cls.healthy)
        cls.published = make_plant(cls.school, cls.healthy, publication_status="published")
        cls.foreign = make_plant(cls.foreign_school, cls.healthy, publication_status="published")
        cls.archived = make_plant(cls.school, cls.healthy, publication_status="published")
        cls.archived.archive()
        cls.project = Project.objects.create(
            school=cls.school, name="Проект", start_date=timezone.now(), end_date=timezone.now(),
        )

    def _auth(self, user):
        self.client.force_authenticate(user=User.objects.get(pk=user.pk) if user else None)

    def _url(self, plant=None):
        return f"/api/v1/plants/{(plant or self.plant).pk}/photos/"

    def _photo_url(self, photo, action="content"):
        return f"/api/v1/plants/photos/{photo.pk}/{action}/"

    def _image(self, fmt="PNG", size=(800, 600), name="photo.jpg"):
        buffer = BytesIO()
        Image.new("RGB", size, "green").save(buffer, format=fmt)
        return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/jpeg")

    def _photo(self, **fields):
        defaults = dict(plant=self.plant, author=self.student,
                        file=self._image(size=(20, 20)), thumbnail=self._image(size=(10, 10)))
        return Photo.objects.create(**(defaults | fields))

    def _upload(self, target=None, expected=(201,), query="", **fields):
        before = list(Photo.objects.order_by("pk").values())
        response = self.client.post(
            self._url(target) + query, {"file": self._image(), **fields}, format="multipart",
        )
        self.assertIn(response.status_code, expected, getattr(response, "data", response.content))
        if response.status_code >= 400:
            self.assertEqual(list(Photo.objects.order_by("pk").values()), before)
        return response

    def _assert_photo(self, row):
        self.assertEqual(set(row), {
            "id", "file", "thumbnail", "taken_at", "has_children", "consent",
            "created_at", "archived_at",
        })
        url = f"/api/v1/plants/photos/{row['id']}/content/"
        self.assertEqual(row["file"], url)
        self.assertEqual(row["thumbnail"], url + "?thumbnail=1")

    def _content(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        try:
            return b"".join(response.streaming_content) if response.streaming else response.content
        finally:
            response.close()

    def _read(self, field):
        with field.open("rb") as stream:
            return stream.read()

    def test_supported_formats_decoded_thumbnail_and_spoofed_links_ignored(self):
        taken_at = "2026-12-07T12:30:00Z"
        for fmt, user in (("JPEG", self.student), ("PNG", self.teacher), ("WEBP", self.admin)):
            with self.subTest(format=fmt, role=user.role):
                self._auth(user)
                response = self._upload(
                    file=self._image(fmt, name="not-an-extension.bin"), taken_at=taken_at,
                    has_children="true", consent="true", author=self.outsider.pk,
                    author_id=self.outsider.pk, plant=self.foreign.pk, plant_id=self.foreign.pk,
                    project=self.project.pk, project_id=self.project.pk,
                )
                row = response.data
                self._assert_photo(row)
                photo = Photo.objects.get(pk=row["id"])
                self.assertEqual((photo.author_id, photo.plant_id), (user.pk, self.plant.pk))
                self.assertIsNone(photo.project_id)
                self.assertEqual(photo.taken_at, parse_datetime(taken_at))
                self.assertEqual(parse_datetime(row["taken_at"]), photo.taken_at)
                self.assertEqual(parse_datetime(row["created_at"]), photo.created_at)
                self.assertTrue(row["has_children"] and row["consent"])
                self.assertIsNone(row["archived_at"])
                with Image.open(BytesIO(self._content(row["file"]))) as image:
                    image.load()
                    self.assertEqual((image.format, image.size), (fmt, (800, 600)))
                with Image.open(BytesIO(self._content(row["thumbnail"]))) as thumbnail:
                    thumbnail.load()
                    self.assertGreater(min(thumbnail.size), 0)
                    self.assertLessEqual(max(thumbnail.size), 400)

    def test_exif_is_removed_orientation_is_applied_and_small_images_are_not_upscaled(self):
        self._auth(self.student)
        image = Image.new("RGB", (120, 60), "green")
        exif = Image.Exif()
        exif[274] = 6
        exif[315] = self.student.username
        buffer = BytesIO()
        image.save(buffer, format="JPEG", exif=exif)
        row = self._upload(file=SimpleUploadedFile(
            "metadata.jpg", buffer.getvalue(), "image/jpeg",
        )).data
        for key in ("file", "thumbnail"):
            with Image.open(BytesIO(self._content(row[key]))) as stored:
                self.assertEqual(stored.size, (60, 120))
                self.assertEqual(dict(stored.getexif()), {})

    def test_optional_fields_default_and_file_is_required(self):
        self._auth(self.student)
        row = self._upload().data
        self._assert_photo(row)
        self.assertIsNone(row["taken_at"])
        self.assertFalse(row["has_children"])
        self.assertFalse(row["consent"])
        count = Photo.objects.count()
        response = self.client.post(self._url(), {}, format="multipart")
        self.assertEqual(response.status_code, 400)
        self.assertIn("file", response.data)
        self.assertEqual(Photo.objects.count(), count)

    def test_consent_and_scalar_validation(self):
        self._auth(self.teacher)
        response = self._upload(expected=(400,), has_children="true", consent="false")
        self.assertIn("consent", response.data)
        self.assertRegex(str(response.data["consent"]).lower(), "согласи")
        self._upload(expected=(400,), has_children="true")
        for field, value in (("taken_at", "not-a-date"), ("has_children", "invalid"),
                             ("consent", "invalid")):
            with self.subTest(field=field):
                response = self._upload(expected=(400,), **{field: value})
                self.assertIn(field, response.data)

    def test_malformed_truncated_and_disguised_gif_are_rejected(self):
        self._auth(self.student)
        for content in (b"not an image", self._image().read()[:40], self._image("GIF").read()):
            with self.subTest(prefix=content[:10]):
                upload = SimpleUploadedFile("looks-valid.png", content, content_type="image/png")
                self._upload(expected=(400,), file=upload)

    def test_size_limit_is_inclusive_ten_mib(self):
        self._auth(self.teacher)
        content = self._image().read().ljust(10 * 1024 * 1024, b"\0")
        self._upload(file=SimpleUploadedFile("boundary.png", content, "image/png"))
        self._upload(expected=(400,), file=SimpleUploadedFile(
            "oversized.png", content + b"\0", "image/png",
        ))

    def test_decompression_bomb_is_rejected_without_large_allocation(self):
        self._auth(self.student)
        for size in ((15, 10), (20, 20)):
            upload = self._image(size=size)
            with self.subTest(size=size), patch.object(Image, "MAX_IMAGE_PIXELS", 100):
                self._upload(expected=(400,), file=upload)

    def test_upload_authentication_school_scope_and_archived_parent(self):
        self._upload(target=self.published, expected=(401,))
        for user in (self.teacher, self.student):
            self._auth(user)
            for query in ("", "?public=1&include_archived=1"):
                self._upload(target=self.foreign, expected=(404,), query=query)
            self._upload(target=self.archived, expected=(400, 404))
        self._auth(self.admin)
        self._upload(target=self.foreign)
        self._upload(target=self.archived, expected=(400, 404))

    def test_ten_active_photos_limit_is_per_plant_and_archive_frees_slot(self):
        photos = [self._photo() for _ in range(9)]
        self._photo(plant=self.published)
        self._photo(archived_at=timezone.now())
        self._auth(self.teacher)
        self._upload()
        self._upload(expected=(400,))
        response = self.client.post(self._photo_url(photos[0], "archive"))
        self.assertIn(response.status_code, (200, 204))
        self._upload()
        self.assertEqual(Photo.objects.filter(plant=self.plant, archived_at=None).count(), 10)

    def test_list_and_embedded_photos_are_active_unpaginated_and_sorted(self):
        now = timezone.now()
        newest = self._photo(taken_at=now - timedelta(days=1))
        fallback = self._photo()
        oldest = self._photo(taken_at=now - timedelta(days=3))
        Photo.objects.filter(pk=newest.pk).update(created_at=now - timedelta(days=7))
        Photo.objects.filter(pk=fallback.pk).update(created_at=now - timedelta(days=2))
        self._photo(archived_at=now)
        self._photo(plant=self.foreign)
        for user in (self.student, self.teacher, self.admin):
            self._auth(user)
            response = self.client.get(self._url(), {"page_size": 1, "page": 2})
            self.assertEqual(response.status_code, 200)
            self.assertIsInstance(response.data, list)
            self.assertEqual([row["id"] for row in response.data],
                             [newest.pk, fallback.pk, oldest.pk])
            detail = self.client.get(f"/api/v1/plants/{self.plant.pk}/")
            self.assertEqual(detail.status_code, 200)
            self.assertEqual(detail.data["photos"], response.data)
            for row in response.data:
                self._assert_photo(row)

    def test_public_retrieve_excludes_legacy_children_without_consent(self):
        safe = self._photo(plant=self.published)
        consented = self._photo(plant=self.published, has_children=True, consent=True)
        self._photo(plant=self.published, has_children=True, consent=False)
        self._photo(plant=self.published, archived_at=timezone.now())
        for user in (None, self.teacher, self.student, self.admin):
            self._auth(user)
            response = self.client.get(
                f"/api/v1/plants/{self.published.pk}/", {"public": "1"} if user else {},
            )
            self.assertEqual(response.status_code, 200)
            rows = response.data["photos"]
            self.assertEqual({row["id"] for row in rows}, {safe.pk, consented.pk})
            for row in rows:
                self._assert_photo(row)

    def test_content_access_checks_both_original_and_thumbnail(self):
        private = self._photo()
        public = self._photo(plant=self.published)
        consented = self._photo(plant=self.published, has_children=True, consent=True)
        unsafe = self._photo(plant=self.published, has_children=True, consent=False)
        for user in (None, self.student, self.teacher, self.admin, self.outsider,
                     self.foreign_student):
            self._auth(user)
            for photo in (private, public, consented, unsafe):
                allowed = user in (self.student, self.teacher, self.admin) and photo != unsafe
                allowed |= user is None and photo in (public, consented)
                for query in ("", "?thumbnail=1", "?public=1", "?thumbnail=1&public=1"):
                    with self.subTest(user=user, photo=photo.pk, query=query):
                        response = self.client.get(self._photo_url(photo) + query)
                        self.assertEqual(response.status_code, 200 if allowed else 404)
                        response.close()

    def test_expired_jwt_does_not_break_public_photo_content(self):
        """Публичное фото опубликованного растения отдаётся даже с просроченным JWT."""
        photo = self._photo(plant=self.published)
        response = self.client.get(
            self._photo_url(photo), **expired_auth_headers(self.student),
        )
        self.assertEqual(response.status_code, 200)
        response.close()

    def test_archived_and_project_only_photos_cannot_be_served(self):
        hidden = self._photo(plant=self.published, archived_at=timezone.now())
        archived_parent = self._photo(plant=self.archived)
        project_only = self._photo(plant=None, project=self.project)
        for user in (None, self.teacher, self.admin):
            self._auth(user)
            for photo in (hidden, archived_parent, project_only):
                for query in ("", "?thumbnail=1&include_archived=1&public=1"):
                    response = self.client.get(self._photo_url(photo) + query)
                    self.assertEqual(response.status_code, 404)

    def test_archive_is_soft_preserves_bytes_and_repeated_archive_is_rejected(self):
        for user in (self.teacher, self.admin):
            self._auth(user)
            photo = self._photo(plant=self.foreign if user == self.admin else self.plant)
            original, thumbnail = self._read(photo.file), self._read(photo.thumbnail)
            response = self.client.post(self._photo_url(photo, "archive"))
            self.assertIn(response.status_code, (200, 204))
            photo.refresh_from_db()
            self.assertIsNotNone(photo.archived_at)
            archived_at = photo.archived_at
            if response.status_code == 200:
                self._assert_photo(response.data)
                self.assertEqual(parse_datetime(response.data["archived_at"]), archived_at)
            self.assertEqual(self._read(photo.file), original)
            self.assertEqual(self._read(photo.thumbnail), thumbnail)
            self.assertEqual(self.client.post(self._photo_url(photo, "archive")).status_code, 400)
            photo.refresh_from_db()
            self.assertEqual(photo.archived_at, archived_at)

    def test_archive_requires_school_teacher_or_admin_and_rejects_project_only(self):
        photo = self._photo(plant=self.published)
        for user, expected in ((None, 401), (self.student, 403), (self.outsider, 404)):
            self._auth(user)
            response = self.client.post(self._photo_url(photo, "archive") + "?public=1")
            self.assertEqual(response.status_code, expected)
            photo.refresh_from_db()
            self.assertIsNone(photo.archived_at)
        project_only = self._photo(plant=None, project=self.project)
        for user in (self.teacher, self.admin):
            self._auth(user)
            self.assertEqual(self.client.post(self._photo_url(project_only, "archive")).status_code,
                             404)

    def test_revoked_membership_or_teacher_approval_does_not_use_public_fallback(self):
        photo = self._photo(plant=self.published)
        teacher_membership = SchoolMembership.objects.get(teacher__user=self.teacher)
        student_membership = ClassMembership.objects.get(student__user=self.student)
        for user, obj, field in ((self.teacher, teacher_membership, "archived_at"),
                                 (self.student, student_membership, "archived_at"),
                                 (self.teacher, self.teacher, "approved_at")):
            original = getattr(obj, field)
            type(obj).objects.filter(pk=obj.pk).update(
                **{field: None if field == "approved_at" else timezone.now()},
            )
            try:
                self._auth(user)
                self._upload(target=self.published, expected=(403, 404))
                self.assertIn(self.client.get(self._photo_url(photo)).status_code, (403, 404))
                response = self.client.post(self._photo_url(photo, "archive"))
                self.assertIn(response.status_code, (403, 404))
                photo.refresh_from_db()
                self.assertIsNone(photo.archived_at)
            finally:
                type(obj).objects.filter(pk=obj.pk).update(**{field: original})

    def test_photo_list_cannot_bypass_school_scope(self):
        self._photo(plant=self.foreign)
        for user in (self.teacher, self.student):
            self._auth(user)
            for query in ("", "?public=1", "?public=1&include_archived=1"):
                with self.subTest(user=user, query=query):
                    self.assertEqual(self.client.get(self._url(self.foreign) + query).status_code,
                                     404)
        self._auth(self.teacher)
        self.assertEqual(self.client.get(self._url(self.archived)).status_code, 404)
        self.assertEqual(self.client.get(self._url()).data, [])

    @override_settings(DEBUG=True, MEDIA_URL="/media/")
    def test_raw_media_urls_are_not_exposed(self):
        photo = self._photo(plant=self.published)
        for user in (None, self.teacher, self.admin):
            self._auth(user)
            for field in (photo.file, photo.thumbnail):
                with self.assertRaises(Resolver404):
                    resolve(field.url)
                self.assertEqual(self.client.get(field.url).status_code, 404)
