import axios from "axios";

import type { PublicMapPlant, PublicPlantDetail } from "../../shared/api/types";

// Plain axios, not shared/api/client: no Bearer, token refresh or login redirect.
export async function fetchPublicMap(signal?: AbortSignal): Promise<PublicMapPlant[]> {
  const { data } = await axios.get<PublicMapPlant[]>("/api/v1/plants/map/", { signal });
  return data;
}

export async function fetchPublicPlant(id: number, signal?: AbortSignal): Promise<PublicPlantDetail> {
  const { data } = await axios.get<PublicPlantDetail>(`/api/v1/plants/${id}/`, {
    params: { public: 1 }, signal,
  });
  // Keep only the public UI fields, even if the detail contract grows later.
  return {
    id: data.id, name: data.name, latitude: data.latitude, longitude: data.longitude,
    status: { name: data.status.name, color: data.status.color },
    species: data.species ? { name: data.species.name } : null,
    school: { name: data.school.name }, place_description: data.place_description,
    photos: data.photos.map((photo) => ({
      id: photo.id, file: photo.file, thumbnail: photo.thumbnail,
      taken_at: photo.taken_at, created_at: photo.created_at,
    })),
  };
}

export function hasValidCoordinates(plant: Pick<PublicMapPlant, "latitude" | "longitude">): boolean {
  return Number.isFinite(plant.latitude) && Number.isFinite(plant.longitude)
    && Math.abs(plant.latitude) <= 90 && Math.abs(plant.longitude) <= 180;
}

export function publicStatusColor(color: unknown): string {
  return typeof color === "string" && /^#[0-9a-f]{6}$/i.test(color) ? color : "#64748b";
}
