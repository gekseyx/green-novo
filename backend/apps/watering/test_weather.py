import io
import json
from datetime import datetime, timedelta
from unittest.mock import patch
from urllib.error import URLError
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase

from .weather import WeatherError, forecast, heat_interval


def response_data():
    today = datetime.now(ZoneInfo("Europe/Moscow")).date()
    return {
        "daily": {
            "time": [(today + timedelta(days=i)).isoformat() for i in range(5)],
            "weather_code": [0, 1, 2, 3, 0],
            "temperature_2m_min": [1, 2, 3, 4, 5],
            "temperature_2m_max": [10, 11, 12, 13, 14],
            "temperature_2m_mean": [5, 6, 7, 8, 9],
            "precipitation_sum": [0, 0.2, 1.5, 0, 0],
        }
    }


class ForecastTests(SimpleTestCase):
    def response(self, payload):
        return io.BytesIO(json.dumps(payload).encode("utf-8"))

    def test_heat_interval(self):
        for days, temperature, expected in ((6, 24.9, 6), (6, 25, 4), (3, 30, 2),
                                            (1, 25, 1), (5, 25, 4)):
            with self.subTest(days=days, temperature=temperature):
                self.assertEqual(heat_interval(days, temperature), expected)
        for days in (0, -1):
            with self.subTest(days=days), self.assertRaises(ValueError):
                heat_interval(days, 25)

    @patch("apps.watering.weather.urlopen")
    def test_three_days_after_today(self, request):
        data = response_data()
        request.return_value = self.response(data)
        result = forecast(44.72, 37.77)
        self.assertEqual([day.date.isoformat() for day in result], data["daily"]["time"][1:4])
        self.assertEqual(result[0].temperature_max, 11)
        self.assertEqual(result[0].temperature_mean, 6)
        self.assertEqual(result[1].precipitation_mm, 1.5)
        params = parse_qs(urlparse(request.call_args.args[0]).query)
        self.assertEqual(params["timezone"], ["Europe/Moscow"])
        self.assertEqual(params["latitude"], ["44.72"])
        self.assertEqual(request.call_args.kwargs["timeout"], 10)

    @patch("apps.watering.weather.urlopen", side_effect=URLError("offline"))
    def test_network_error(self, request):
        with self.assertRaisesMessage(WeatherError, "Не удалось получить прогноз"):
            forecast(44.72, 37.77)

    @patch("apps.watering.weather.urlopen")
    def test_invalid_and_incomplete_data(self, request):
        for corrupt in (None, True, -1):
            data = response_data()
            data["daily"]["precipitation_sum"][2] = corrupt
            request.return_value = self.response(data)
            with self.subTest(value=corrupt), self.assertRaises(WeatherError):
                forecast(44.72, 37.77)
        data = response_data()
        data["daily"]["time"] = data["daily"]["time"][:3]
        request.return_value = self.response(data)
        with self.assertRaises(WeatherError):
            forecast(44.72, 37.77)

    @patch("apps.watering.weather.urlopen")
    def test_duplicate_or_missing_days(self, request):
        data = response_data()
        data["daily"]["time"][1] = data["daily"]["time"][0]
        request.return_value = self.response(data)
        with self.assertRaises(WeatherError):
            forecast(44.72, 37.77)

    def test_invalid_location_or_timezone(self):
        for latitude, longitude, zone in ((91, 0, "Europe/Moscow"), (0, 181, "Europe/Moscow"),
                                         (0, 0, "bad/timezone")):
            with self.subTest(zone=zone), self.assertRaises(WeatherError):
                forecast(latitude, longitude, timezone_name=zone)

    @patch("apps.watering.management.commands.weather_forecast.Plant.objects.get")
    @patch("apps.watering.management.commands.weather_forecast.forecast")
    def test_command_displays_forecast(self, get_forecast, get_plant):
        get_plant.return_value.latitude = 44.72
        get_plant.return_value.longitude = 37.77
        get_forecast.return_value = []
        output = io.StringIO()
        call_command("weather_forecast", 123, stdout=output)
        self.assertEqual(json.loads(output.getvalue()), [])
        get_forecast.assert_called_once_with(44.72, 37.77, timezone_name="Europe/Moscow")

    @patch("apps.watering.management.commands.weather_forecast.Plant.objects.get")
    @patch("apps.watering.management.commands.weather_forecast.forecast")
    def test_command_reports_service_failure(self, get_forecast, get_plant):
        get_plant.return_value.latitude = 44.72
        get_plant.return_value.longitude = 37.77
        get_forecast.side_effect = WeatherError("Прогноз недоступен")
        with self.assertRaisesMessage(CommandError, "Прогноз недоступен"):
            call_command("weather_forecast", 123)
