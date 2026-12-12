from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import School  # <-- Исправлено: School в accounts

# Импортируем модели из правильных приложений
from apps.plants.models import Plant, Status

User = get_user_model()


# build: K7D4B7

class DiaryApiTests(APITestCase):
    def setUp(self):
        # 1. Создаем ученика
        self.user = User.objects.create_user(
            username="S0001",
            password="pass-12345",
            role="student"
        )
        self.client.force_authenticate(self.user)

        # 2. Создаем школу (из accounts) и статус (из plants)
        self.school = School.objects.create(name="Тестовая школа")
        self.status = Status.objects.create(name="Здоровое", color="#00ff00")

        # 3. Создаем растение и закрепляем его за нашим учеником
        self.plant = Plant.objects.create(
            school=self.school,
            status=self.status,
            name="Тестовое растение",
            place_description="Тестовое место",
            planting_date=timezone.now(),
            latitude=0.0,
            longitude=0.0,
            responsible_user=self.user
        )

    def test_requires_authentication(self):
        self.client.force_authenticate(None)
        response = self.client.get(reverse("diary-entries-list"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_photo_upload_without_file_uses_standard_detail_error(self):
        response = self.client.post(reverse("photo-upload"), {}, format="multipart")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data, {"detail": "Файл не передан"})

    def test_create_and_list_entries(self):
        # Отправляем запрос с новыми обязательными полями
        response = self.client.post(
            reverse("diary-entries-list"),
            {
                "plant": self.plant.id,
                "entry_kind": "observation",
                "event_date": timezone.now().date().isoformat(),
                "comment": "Появился новый лист"
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        # Проверяем, что запись появилась в ленте
        listing = self.client.get(reverse("diary-entries-list"))
        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        self.assertEqual(listing.data["count"], 1)
        self.assertIn("новый лист", listing.data["results"][0]["comment"])