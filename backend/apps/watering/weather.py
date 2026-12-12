"""Получение прогноза Open-Meteo без изменения расписаний полива."""

import json
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"


class WeatherError(Exception):
    """Прогноз недоступен или содержит неполные данные."""


@dataclass(frozen=True)
class WeatherDay:
    date: date
    code: int
    temperature_min: float
    temperature_max: float
    temperature_mean: float
    precipitation_mm: float


def heat_interval(interval_days: int, temperature_mean: float) -> int:
    """Вернуть интервал при жаре, округляя половину дня в большую сторону."""
    if type(interval_days) is not int or interval_days < 1:
        raise ValueError("Интервал полива должен быть положительным целым числом.")
    if not math.isfinite(temperature_mean):
        raise ValueError("Температура должна быть конечным числом.")
    if temperature_mean < 25:
        return interval_days
    return max(1, (interval_days * 7 + 5) // 10)


def forecast(
    latitude: float, longitude: float, *, timezone_name: str = "Europe/Moscow"
) -> list[WeatherDay]:
    """Три дня начиная с завтрашнего, в указанном часовом поясе."""
    if not (math.isfinite(latitude) and -90 <= latitude <= 90):
        raise WeatherError("Некорректная широта растения.")
    if not (math.isfinite(longitude) and -180 <= longitude <= 180):
        raise WeatherError("Некорректная долгота растения.")
    try:
        location_timezone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise WeatherError("Неизвестный часовой пояс.") from exc

    # timezone явно задаёт границы суток для прогноза, а не часовой пояс сервера.
    params = urlencode({
        "latitude": latitude,
        "longitude": longitude,
        "timezone": timezone_name,
        "forecast_days": 5,
        "daily": (
            "weather_code,temperature_2m_min,temperature_2m_max,"
            "temperature_2m_mean,precipitation_sum"
        ),
    })
    try:
        with urlopen(f"{OPEN_METEO_URL}?{params}", timeout=10) as response:
            payload = json.load(response)
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, UnicodeError) as exc:
        raise WeatherError("Не удалось получить прогноз погоды.") from exc

    try:
        daily = payload["daily"]
        keys = (
            "time", "weather_code", "temperature_2m_min", "temperature_2m_max",
            "temperature_2m_mean", "precipitation_sum",
        )
        columns = [daily[key] for key in keys]
        if any(not isinstance(column, list) or len(column) != 5 for column in columns):
            raise ValueError("invalid forecast columns")
        result = []
        for day, code, minimum, maximum, mean, rain in zip(*columns, strict=True):
            day = date.fromisoformat(day)
            if type(code) is not int or any(
                type(value) not in (int, float) or not math.isfinite(value)
                for value in (minimum, maximum, mean, rain)
            ) or rain < 0 or minimum > mean or mean > maximum:
                raise ValueError("invalid forecast values")
            result.append(WeatherDay(day, code, minimum, maximum, mean, rain))
        today = datetime.now(location_timezone).date()
        by_date = {entry.date: entry for entry in result}
        if len(by_date) != len(result):
            raise ValueError("duplicate dates")
        return [by_date[today + timedelta(days=offset)] for offset in range(1, 4)]
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise WeatherError("Сервис погоды вернул неполный прогноз.") from exc
