from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from django.utils import timezone

from .weather import WeatherDay
from .weather_store import DEFAULT_LOCATION, DEFAULT_TIMEZONE, save_forecast

User = get_user_model()


class WateringApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="T0001", password="pass-12345")
        self.client.force_authenticate(self.user)

    def test_requires_authentication(self):
        self.client.force_authenticate(None)
        response = self.client.get(reverse("watering-schedules-list"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_weather_requires_authentication_and_returns_stored_values(self):
        day = WeatherDay(timezone.localdate(), 1, 12, 20, 16, 2)
        save_forecast(*DEFAULT_LOCATION, DEFAULT_TIMEZONE, [day])
        response = self.client.get(reverse("watering-weather"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data[0]["precipitation"], 2)
        self.assertIn("fetchedAt", response.data[0])
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(reverse("watering-weather")).status_code, 401)

    def test_schedule_requires_a_plant(self):
        response = self.client.post(
            reverse("watering-schedules-list"),
            {"interval_days": 5, "notes": "Поливать утром"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        listing = self.client.get(reverse("watering-schedules-list"))
        self.assertEqual(listing.status_code, status.HTTP_200_OK)
        self.assertEqual(listing.data["count"], 0)
