import { useCallback, useRef, useState } from "react";

export interface Plant {
  id: string;
  name: string;
  place: string;
  interval: number;
  volume: number;
  status?: "dead";
}

export interface Log {
  at: string;
  by: string;
}

export interface Schedule {
  id: string;
  plantId: string;
  interval: number;
  volume: number;
  time: string;
  notes: string;
  soil: string;
  moisture: string;
  weather: boolean;
  next: string;
  last: string | null;
  logs: Log[];
}

export interface ScheduleValues {
  interval: number;
  volume: number;
  time: string;
  notes: string;
  soil: string;
  moisture: string;
  weather: boolean;
}

export type WateringStatus = "today" | "overdue" | "normal" | "just";

export interface WateringData {
  schedules: Schedule[];
  notifications: boolean;
}

// Демонстрационные нормы до подключения настоящего справочника растений.
export const PLANTS: Plant[] = [
  { id: "bean", name: "Фасоль обыкновенная", place: "Кабинет 204", interval: 3, volume: 150 },
  { id: "ficus", name: "Фикус", place: "Кабинет 204", interval: 4, volume: 200 },
  { id: "oak", name: "Дуб черешчатый", place: "Грядка 3", interval: 4, volume: 300 },
  { id: "rose", name: "Розарий", place: "Южная зона", interval: 3, volume: 500 },
  { id: "basil", name: "Базилик зелёный", place: "Кабинет 204", interval: 2, volume: 100 },
  { id: "geranium", name: "Герань", place: "Кабинет 204", interval: 4, volume: 150 },
];

const STORAGE_KEY = "green-novo-watering-demo-v1";

export function addDays(input: Date | string, days: number): Date {
  const result = new Date(input);
  result.setDate(result.getDate() + days);
  return result;
}

export function isSameDay(a: Date | string, b: Date | string): boolean {
  const first = new Date(a);
  const second = new Date(b);
  return first.getFullYear() === second.getFullYear() && first.getMonth() === second.getMonth() && first.getDate() === second.getDate();
}

export function getStatus(schedule: Schedule, now = new Date()): WateringStatus {
  const elapsed = schedule.last ? now.getTime() - new Date(schedule.last).getTime() : Infinity;
  if (elapsed >= 0 && elapsed < 2 * 60 * 60 * 1000) return "just";
  if (isSameDay(schedule.next, now)) return "today";
  return new Date(schedule.next).getTime() < now.getTime() ? "overdue" : "normal";
}

export const STATUS_LABELS: Record<WateringStatus, string> = {
  today: "Поливать сегодня",
  overdue: "Просрочено",
  normal: "В норме",
  just: "Только что полили",
};

export function formatDate(value: Date | string): string {
  return new Date(value).toLocaleDateString("ru-RU", { day: "numeric", month: "short", year: "numeric" });
}

export function formatDateTime(value: Date | string): string {
  return new Date(value).toLocaleString("ru-RU", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

export function scheduleForPlant(schedules: Schedule[], plantId: string): Schedule | undefined {
  return schedules.find((schedule) => schedule.plantId === plantId);
}

export function plannedOn(schedule: Schedule, date: Date): boolean {
  const next = new Date(schedule.next);
  const targetDay = Date.UTC(date.getFullYear(), date.getMonth(), date.getDate());
  const nextDay = Date.UTC(next.getFullYear(), next.getMonth(), next.getDate());
  const difference = (targetDay - nextDay) / 86_400_000;
  return difference >= 0 && difference % schedule.interval === 0;
}

export function defaultValues(plant: Plant): ScheduleValues {
  return { interval: plant.interval, volume: plant.volume, time: "09:00", notes: "", soil: "", moisture: "", weather: true };
}

function seedData(): WateringData {
  const now = new Date();
  const sample = [
    { plantId: "bean", next: 0, last: -3, time: "09:00" },
    { plantId: "ficus", next: -1, last: -5, time: "09:00" },
    { plantId: "oak", next: 2, last: -2, time: "10:00" },
    { plantId: "rose", next: 0, last: -3, time: "09:00" },
  ];
  return {
    notifications: true,
    schedules: sample.map((entry) => {
      const plant = PLANTS.find((item) => item.id === entry.plantId)!;
      const last = addDays(now, entry.last).toISOString();
      return { id: `schedule-${plant.id}`, plantId: plant.id, ...defaultValues(plant), time: entry.time, next: addDays(now, entry.next).toISOString(), last, logs: plant.id === "rose" ? [] : [{ at: last, by: "Дежурный класса" }] };
    }),
  };
}

function validData(value: unknown): value is WateringData {
  if (!value || typeof value !== "object") return false;
  const data = value as Partial<WateringData>;
  if (typeof data.notifications !== "boolean" || !Array.isArray(data.schedules)) return false;
  const ids = new Set<string>();
  const plantIds = new Set<string>();
  return data.schedules.every((item: Schedule) => {
    if (!item || typeof item !== "object" || typeof item.id !== "string" || typeof item.plantId !== "string" || !PLANTS.some((p) => p.id === item.plantId) || ids.has(item.id) || plantIds.has(item.plantId) || !Number.isInteger(item.interval) || item.interval < 1 || !Number.isFinite(item.volume) || item.volume < 0 || typeof item.time !== "string" || typeof item.notes !== "string" || typeof item.soil !== "string" || typeof item.moisture !== "string" || typeof item.weather !== "boolean" || typeof item.next !== "string" || !Number.isFinite(Date.parse(item.next)) || (item.last !== null && (typeof item.last !== "string" || !Number.isFinite(Date.parse(item.last)))) || !Array.isArray(item.logs) || !item.logs.every((log: Log) => !!log && typeof log.at === "string" && Number.isFinite(Date.parse(log.at)) && typeof log.by === "string")) return false;
    ids.add(item.id);
    plantIds.add(item.plantId);
    return true;
  });
}

function loadData(): WateringData {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored) {
      const parsed: unknown = JSON.parse(stored);
      if (validData(parsed)) return parsed;
    }
  } catch {
    // Просмотр остаётся доступен, если браузер блокирует хранилище.
  }
  return seedData();
}

function makeId(): string {
  return globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

// Изменения записываются целиком, чтобы расписание и первый полив не разделялись.
export function useWatering() {
  const [data, setData] = useState<WateringData>(loadData);
  const [error, setError] = useState<string | null>(null);
  const current = useRef(data);

  const commit = useCallback((next: WateringData): boolean => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      current.current = next;
      setData(next);
      setError(null);
      return true;
    } catch {
      setError("Не удалось сохранить данные в браузере. Повторите попытку.");
      return false;
    }
  }, []);

  const saveSchedule = useCallback((plantId: string, values: ScheduleValues): Schedule | null => {
    const plant = PLANTS.find((item) => item.id === plantId);
    if (!plant || plant.status === "dead" || !Number.isInteger(values.interval) || values.interval < 1 || !Number.isFinite(values.volume) || values.volume < 0) {
      setError("Проверьте интервал и объём воды.");
      return null;
    }
    const existing = scheduleForPlant(current.current.schedules, plantId);
    const schedule: Schedule = {
      id: existing?.id ?? makeId(), plantId, ...values,
      next: addDays(new Date(), values.interval).toISOString(),
      last: existing?.last ?? null, logs: existing?.logs ?? [],
    };
    const schedules = existing
      ? current.current.schedules.map((item) => item.id === existing.id ? schedule : item)
      : [...current.current.schedules, schedule];
    return commit({ ...current.current, schedules }) ? schedule : null;
  }, [commit]);

  const markWatered = useCallback((plantId: string): Schedule | null => {
    const plant = PLANTS.find((item) => item.id === plantId);
    if (!plant || plant.status === "dead") {
      setError("Полив для этого растения недоступен.");
      return null;
    }
    const existing = scheduleForPlant(current.current.schedules, plantId);
    const now = new Date();
    const at = now.toISOString();
    const values = existing ?? defaultValues(plant);
    const schedule: Schedule = {
      ...values, id: existing?.id ?? makeId(), plantId,
      last: at, next: addDays(now, values.interval).toISOString(),
      logs: [{ at, by: "Дежурный класса" }, ...(existing?.logs ?? [])],
    };
    const schedules = existing
      ? current.current.schedules.map((item) => item.id === existing.id ? schedule : item)
      : [...current.current.schedules, schedule];
    return commit({ ...current.current, schedules }) ? schedule : null;
  }, [commit]);

  const setNotifications = useCallback((enabled: boolean): boolean => commit({ ...current.current, notifications: enabled }), [commit]);
  const clearError = useCallback(() => setError(null), []);

  return { plants: PLANTS, schedules: data.schedules, notifications: data.notifications, saveSchedule, markWatered, setNotifications, error, clearError };
}
