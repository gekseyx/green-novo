from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

User = get_user_model()


class DiaryApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="T0001", password="pass-12345")
        self.client.force_authenticate(self.user)

    def test_requires_authentication(self):
        self.client.force_authenticate(None)
        response = self.client.get(reverse("diary-entries-list"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_create_and_list_entries(self):
        response = self.client.post(
            reverse("diary-entries-list"),
            {"text": "Появился новый лист"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        listing = self.client.get(reverse("diary-entries-list"))
        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        self.assertEqual(listing.data["count"], 1)
        self.assertIn("новый лист", listing.data["results"][0]["text"])
