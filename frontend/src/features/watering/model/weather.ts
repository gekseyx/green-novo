import { api } from "../../../shared/api/client";

export type WeatherDay = {
  date: string;
  code: number;
  minTemperature: number;
  maxTemperature: number;
  precipitation: number;
  fetchedAt: string;
};

// Временно используем координаты Новороссийска. В дальнейшем их должна
// предоставлять информация о местоположении школы.
const LOCATION = { timezone: "Europe/Moscow" };

export function todayInSchoolTimezone(): string {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: LOCATION.timezone, year: "numeric", month: "2-digit", day: "2-digit",
  }).formatToParts(new Date());
  const part = (type: Intl.DateTimeFormatPartTypes) => parts.find((item) => item.type === type)?.value;
  return `${part("year")}-${part("month")}-${part("day")}`;
}

// Сервер возвращает сохранённый прогноз, без обращения браузера к Open-Meteo.
export async function fetchWeather(signal: AbortSignal): Promise<WeatherDay[]> {
  const { data } = await api.get<WeatherDay[]>("/watering/weather/", { signal });
  if (!Array.isArray(data)) {
    throw new Error("Invalid weather forecast");
  }
  return data;
}
