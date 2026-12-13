import { api } from "../../shared/api/client";
import type { Paginated } from "../../shared/api/types";

// Типы отражают серверный API; они не связаны с локальными данными макета.
export type WateringStatus = "in_schedule" | "watering_today" | "overdue" | "just_watered";

export interface WateringScheduleResponse {
  id: number;
  plant: number | null;
  owner: number | null;
  norm_source: number | null;
  interval_days: number;
  water_amount_ml: number | null;
  preferred_watering_time: string | null;
  notes: string;
  last_watered_at: string | null;
  next_watering_date: string | null;
  status: WateringStatus | null;
  weather_adjustment_enabled: boolean;
  created_at: string;
  updated_at: string;
}

export interface WateringLogResponse {
  id: number;
  plant: number | null;
  schedule: number | null;
  watered_by: number;
  watered_at: string;
  scheduled_next_date: string | null;
  planned_water_amount_ml: number | null;
  interval_days_at_watering: number | null;
  status: "normal" | "overdue";
  cancelled_at: string | null;
  cancelled_by: number | null;
  cancellation_reason: string;
  created_at: string;
}

export interface CreateScheduleInput {
  plant: number;
  interval_days: number;
  water_amount_ml?: number | null;
  preferred_watering_time?: string | null;
  notes?: string;
}

export type UpdateScheduleInput = Partial<Omit<CreateScheduleInput, "plant">>;

export interface PageOptions {
  page?: number;
  pageSize?: number;
  signal?: AbortSignal;
}

// Возвращаем одну страницу без потери сведений о следующих страницах.
export async function fetchSchedules(options: PageOptions = {}): Promise<Paginated<WateringScheduleResponse>> {
  const { data } = await api.get<Paginated<WateringScheduleResponse>>("/watering/schedules/", {
    params: { page: options.page, page_size: options.pageSize }, signal: options.signal,
  });
  return data;
}

export async function fetchWateringLogs(plantId: number, options: PageOptions = {}): Promise<Paginated<WateringLogResponse>> {
  const { data } = await api.get<Paginated<WateringLogResponse>>("/watering/logs/", {
    params: { plant: plantId, page: options.page, page_size: options.pageSize }, signal: options.signal,
  });
  return data;
}

export async function fetchAllSchedules(signal?: AbortSignal): Promise<WateringScheduleResponse[]> {
  const items: WateringScheduleResponse[] = [];
  let page = 1;
  for (;;) {
    const result = await fetchSchedules({ page, signal });
    items.push(...result.results);
    if (!result.next) return items;
    page += 1;
  }
}

export async function fetchAllWateringLogs(plantId: number, signal?: AbortSignal): Promise<WateringLogResponse[]> {
  const items: WateringLogResponse[] = [];
  let page = 1;
  for (;;) {
    const result = await fetchWateringLogs(plantId, { page, signal });
    items.push(...result.results);
    if (!result.next) return items;
    page += 1;
  }
}

// Сервер проверяет права, готовую норму и запрет повторного полива.
export async function markPlantWatered(plantId: number): Promise<WateringLogResponse> {
  const { data } = await api.post<WateringLogResponse>(`/watering/plants/${plantId}/water/`);
  return data;
}

export async function cancelWatering(plantId: number, logId: number, reason: string): Promise<WateringLogResponse> {
  const { data } = await api.post<WateringLogResponse>(`/watering/plants/${plantId}/cancel-watering/`, {
    log_id: logId, reason,
  });
  return data;
}

export async function assignScheduleFromNorm(plantId: number): Promise<WateringScheduleResponse> {
  const { data } = await api.post<WateringScheduleResponse>(`/watering/plants/${plantId}/assign-schedule/`);
  return data;
}

export async function createSchedule(input: CreateScheduleInput): Promise<WateringScheduleResponse> {
  const { data } = await api.post<WateringScheduleResponse>("/watering/schedules/", input);
  return data;
}

export async function updateSchedule(scheduleId: number, input: UpdateScheduleInput): Promise<WateringScheduleResponse> {
  const { data } = await api.patch<WateringScheduleResponse>(`/watering/schedules/${scheduleId}/`, input);
  return data;
}
