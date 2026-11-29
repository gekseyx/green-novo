// Общие типы API. Типы конкретных модулей команды держат в своих feature-папках.

export interface User {
  id: string;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  date_joined: string;
}

export interface Plant {
  id: string;
  owner: string;
  name: string;
  species: string;
  description: string;
  created_at: string;
  updated_at: string;
}

export interface WateringSchedule {
  id: string;
  plant: string;
  plant_name: string;
  interval_days: number;
  notes: string;
}

export interface DiaryEntry {
  id: string;
  plant: string;
  plant_name: string;
  text: string;
  created_at: string;
}

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}
