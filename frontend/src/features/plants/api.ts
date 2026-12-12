import { isAxiosError } from "axios";

import { api } from "../../shared/api/client";
import type {
  Paginated, Plant, PlantHistoryEntry, PlantPhenophase, PlantPhoto, PlantSpecies,
  PlantRequest, PlantRequestStatus, PlantRequestWrite, PlantStatus, PlantWrite,
} from "../../shared/api/types";

async function fetchAll<T>(path: string, params: Record<string, string | number> = {}, signal?: AbortSignal): Promise<T[]> {
  const results: T[] = [];
  let page = 1;
  for (;;) {
    const { data } = await api.get<Paginated<T>>(path, { params: { ...params, page }, signal });
    results.push(...data.results);
    if (!data.next) return results;
    page += 1;
  }
}

export function fetchPlants(mode: "active" | "pending" | "archive", signal?: AbortSignal): Promise<Plant[]> {
  const params: Record<string, string | number> = {};
  if (mode === "pending") params.publication_status = "pending";
  if (mode === "archive") params.include_archived = 1;
  return fetchAll<Plant>("/plants/", params, signal).then((plants) =>
    mode === "archive" ? plants.filter((plant) => plant.archived_at !== null) : plants,
  );
}

export async function fetchPlant(id: number, includeArchived: boolean, signal?: AbortSignal): Promise<Plant> {
  const { data } = await api.get<Plant>(`/plants/${id}/`, {
    params: includeArchived ? { include_archived: 1 } : {}, signal,
  });
  return data;
}

export interface PlantPhotoUpload {
  file: File;
  taken_at?: string;
  has_children: boolean;
  consent: boolean;
}

export async function uploadPlantPhoto(plantId: number, photo: PlantPhotoUpload): Promise<PlantPhoto> {
  const body = new FormData();
  body.append("file", photo.file);
  if (photo.taken_at) body.append("taken_at", photo.taken_at);
  body.append("has_children", String(photo.has_children));
  body.append("consent", String(photo.consent));
  const { data } = await api.post<PlantPhoto>(`/plants/${plantId}/photos/`, body);
  return data;
}

export async function fetchPlantPhotoContent(id: number, thumbnail: boolean, signal?: AbortSignal): Promise<Blob> {
  try {
    // Use only the known same-origin endpoint, never URLs supplied in photo metadata.
    const { data } = await api.get<Blob>(`/plants/photos/${id}/content/`, {
      params: thumbnail ? { thumbnail: 1 } : {}, responseType: "blob", signal,
    });
    return data;
  } catch (error) {
    // Axios also returns JSON error bodies as blobs for this request type.
    if (isAxiosError(error) && error.response?.data instanceof Blob) {
      try { error.response.data = JSON.parse(await error.response.data.text()); } catch { /* Keep the generic server error. */ }
    }
    throw error;
  }
}

export function fetchPlantHistory(id: number, includeArchived: boolean, page: number, signal?: AbortSignal) {
  return api.get<Paginated<PlantHistoryEntry>>(`/plants/${id}/history/`, {
    params: { page, ...(includeArchived ? { include_archived: 1 } : {}) }, signal,
  }).then(({ data }) => data);
}

export async function fetchReferences(signal?: AbortSignal) {
  const [species, statuses, phenophases] = await Promise.all([
    fetchAll<PlantSpecies>("/plants/species/", {}, signal),
    fetchAll<PlantStatus>("/plants/statuses/", {}, signal),
    fetchAll<PlantPhenophase>("/plants/phenophases/", {}, signal),
  ]);
  return { species, statuses, phenophases };
}

export async function savePlant(payload: Partial<PlantWrite>, id?: number): Promise<Plant> {
  const { data } = id === undefined
    ? await api.post<Plant>("/plants/", payload)
    : await api.patch<Plant>(`/plants/${id}/`, payload);
  return data;
}

export function fetchPlantRequests(mine: boolean, status?: PlantRequestStatus, signal?: AbortSignal) {
  return fetchAll<PlantRequest>("/plants/requests/", {
    ...(mine ? { mine: 1 } : {}), ...(status ? { status } : {}),
  }, signal);
}

export async function createPlantRequest(payload: PlantRequestWrite): Promise<PlantRequest> {
  const body = new FormData();
  body.append("type", payload.type);
  body.append("problem_description", payload.problem_description);
  if (payload.plant !== undefined) body.append("plant", String(payload.plant));
  if (payload.proposed_species) body.append("proposed_species", payload.proposed_species);
  if (payload.photo_file) body.append("photo_file", payload.photo_file);
  const { data } = await api.post<PlantRequest>("/plants/requests/", body);
  return data;
}

export interface PlantRequestDecision {
  speciesId?: number;
  reason?: string;
}

export async function decidePlantRequest(
  id: number, decision: "approve" | "reject", options: PlantRequestDecision = {},
): Promise<PlantRequest> {
  const reason = options.reason?.trim();
  const body: { species_id?: number; reason?: string } = {};
  if (decision === "approve" && options.speciesId !== undefined) body.species_id = options.speciesId;
  if (decision === "reject") body.reason = reason ?? "";
  else if (reason) body.reason = reason;
  const { data } = await api.post<PlantRequest>(`/plants/requests/${id}/${decision}/`, body);
  return data;
}

export type PlantAction = "submit" | "publish" | "reject" | "archive" | "restore";

export async function actOnPlant(id: number, action: PlantAction, rejection?: { reason: string; comment: string }): Promise<Plant> {
  const { data } = await api.post<Plant>(`/plants/${id}/${action}/`, rejection ?? {});
  return data;
}

const fieldLabels: Record<string, string> = {
  name: "Название", species_id: "Вид", status_id: "Состояние", phenophase_id: "Фенофаза",
  place_description: "Описание места", planting_date: "Дата посадки", last_pruning_at: "Дата кронирования",
  latitude: "Широта", longitude: "Долгота", soil_type: "Тип почвы",
  soil_moisture_target_percent: "Целевая влажность", reason: "Причина", comment: "Комментарий",
  publication_status: "Публикация", archived_at: "Архив", detail: "", non_field_errors: "",
  type: "Тип заявки", plant: "Растение", new_plant: "Новое растение", photo_file: "Фото",
  proposed_species: "Предложенный вид", problem_description: "Описание",
  file: "Фотография", taken_at: "Дата съёмки", has_children: "Дети на фотографии", consent: "Согласие",
};

const notFoundLabels: Record<string, string> = {
  plant: "Растение с таким номером не найдено",
  photo: "Фотография не найдена",
  request: "Заявка не найдена",
  species: "Вид растения не найден",
  status: "Статус растения не найден",
  phenophase: "Фенофаза не найдена",
  project: "Проект не найден",
};

function humanizeErrorMessage(message: string): string {
  const russian = /^Не нашлось\s+(.+?),\s*подходящих под запрос\.?$/.exec(message.trim());
  const english = /^No\s+(.+?)\s+matches the given query\.?$/.exec(message.trim());
  const model = (russian?.[1] ?? english?.[1])?.toLowerCase();
  if (!model) return message;
  return notFoundLabels[model] ?? "Запрашиваемые данные не найдены";
}

function errorText(value: unknown): string {
  if (typeof value === "string") return humanizeErrorMessage(value);
  if (Array.isArray(value)) return value.map(errorText).join(" ");
  if (value && typeof value === "object") {
    return Object.entries(value).map(([key, detail]) => {
      const label = fieldLabels[key] ?? key;
      return `${label ? `${label}: ` : ""}${errorText(detail)}`;
    }).join(" ");
  }
  return "";
}

export function plantError(error: unknown): string {
  if (isAxiosError(error)) {
    const data: unknown = error.response?.data;
    if (data && typeof data === "object") {
      const message = errorText(data);
      if (message) return message;
    }
    return error.response ? "Сервер недоступен. Попробуйте ещё раз." : "Нет связи с сервером. Проверьте подключение.";
  }
  return "Не удалось выполнить действие. Попробуйте ещё раз.";
}
