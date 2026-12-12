import { useQuery } from "@tanstack/react-query";
import { IonButton, IonIcon } from "@ionic/react";
import { cloudOutline, cloudyOutline, partlySunnyOutline, rainyOutline, snowOutline, sunnyOutline, thunderstormOutline } from "ionicons/icons";
import { fetchWeather, todayInSchoolTimezone } from "../model/weather";

// Коды состояния погоды Open-Meteo (WMO) и соответствующие иконки.
function weatherIcon(code: number): { icon: string; label: string } {
  if (code === 0) return { icon: sunnyOutline, label: "Ясно" };
  if (code === 1 || code === 2) return { icon: partlySunnyOutline, label: "Переменная облачность" };
  if (code === 3) return { icon: cloudyOutline, label: "Пасмурно" };
  if (code === 45 || code === 48) return { icon: cloudOutline, label: "Туман" };
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return { icon: snowOutline, label: "Снег" };
  if (code >= 95 && code <= 99) return { icon: thunderstormOutline, label: "Гроза" };
  if ((code >= 51 && code <= 67) || (code >= 80 && code <= 82)) return { icon: rainyOutline, label: "Осадки" };
  return { icon: cloudOutline, label: "Погода" };
}

function formatDay(date: string): string {
  return new Intl.DateTimeFormat("ru-RU", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" })
    .format(new Date(`${date}T12:00:00Z`));
}

// Прогноз на три дня после сегодняшней даты в часовом поясе школы.
export function WeatherForecast() {
  const { data, isPending, isError, refetch } = useQuery({
    queryKey: ["watering-weather", "novorossiysk"],
    queryFn: ({ signal }) => fetchWeather(signal),
    staleTime: 30 * 60 * 1000,
    refetchInterval: 30 * 60 * 1000,
  });
  const days = data?.filter((day) => day.date > todayInSchoolTimezone()).slice(0, 3) ?? [];

  return <section className="watering-weather" aria-label="Прогноз погоды">
    <div className="watering-weather-heading"><strong>Погода · Новороссийск</strong><IonButton fill="clear" size="small" href="https://open-meteo.com/" target="_blank" rel="noreferrer">Open-Meteo</IonButton></div>
    {isPending ? <small role="status">Загружаем прогноз...</small> : isError || days.length === 0 ?
      <div className="watering-weather-error"><small>Прогноз пока недоступен</small><IonButton type="button" fill="clear" size="small" onClick={() => void refetch()}>Повторить</IonButton></div> :
      <><small>Обновлено: {new Intl.DateTimeFormat("ru-RU", { dateStyle: "short", timeStyle: "short", timeZone: "Europe/Moscow" }).format(new Date(days[0].fetchedAt))}</small><div className="watering-weather-days">{days.map((day) => {
        const { icon, label } = weatherIcon(day.code);
        return <div className="watering-weather-day" key={day.date}>
          <span>{formatDay(day.date)}</span>
          <IonIcon icon={icon} aria-label={label} />
          <strong aria-label={`Температура от ${Math.round(day.minTemperature)} до ${Math.round(day.maxTemperature)} градусов`}>{Math.round(day.maxTemperature)}° / {Math.round(day.minTemperature)}°</strong>
          <small>Осадки: {day.precipitation.toLocaleString("ru-RU")} мм</small>
        </div>;
      })}</div></>}
  </section>;
}
