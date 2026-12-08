import axios from "axios";

export type WeatherDay = {
  date: string;
  code: number;
  minTemperature: number;
  maxTemperature: number;
  precipitation: number;
};

// Временно используем координаты Новороссийска. В дальнейшем их должна
// предоставлять информация о местоположении школы.
const LOCATION = { latitude: 44.7239, longitude: 37.7689, timezone: "Europe/Moscow" };

export function todayInSchoolTimezone(): string {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: LOCATION.timezone, year: "numeric", month: "2-digit", day: "2-digit",
  }).formatToParts(new Date());
  const part = (type: Intl.DateTimeFormatPartTypes) => parts.find((item) => item.type === type)?.value;
  return `${part("year")}-${part("month")}-${part("day")}`;
}

// Получаем ежедневный прогноз; корректировка расписания здесь не выполняется.
export async function fetchWeather(signal: AbortSignal): Promise<WeatherDay[]> {
  const { data } = await axios.get("https://api.open-meteo.com/v1/forecast", {
    params: {
      latitude: LOCATION.latitude,
      longitude: LOCATION.longitude,
      timezone: LOCATION.timezone,
      forecast_days: 5,
      daily: "weather_code,temperature_2m_min,temperature_2m_max,precipitation_sum",
    },
    timeout: 10000,
    signal,
  });

  const daily = data?.daily;
  const keys = ["time", "weather_code", "temperature_2m_min", "temperature_2m_max", "precipitation_sum"] as const;
  if (!daily || keys.some((key) => !Array.isArray(daily[key]) || daily[key].length !== 5)) {
    throw new Error("Invalid weather forecast");
  }

  return daily.time.map((date: unknown, index: number) => {
    const code = daily.weather_code[index];
    const minTemperature = daily.temperature_2m_min[index];
    const maxTemperature = daily.temperature_2m_max[index];
    const precipitation = daily.precipitation_sum[index];
    if (typeof date !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(date) ||
        ![code, minTemperature, maxTemperature, precipitation].every((value) => typeof value === "number" && Number.isFinite(value)) ||
        !Number.isInteger(code) || precipitation < 0) {
      throw new Error("Invalid weather forecast");
    }
    return { date, code, minTemperature, maxTemperature, precipitation };
  });
}
