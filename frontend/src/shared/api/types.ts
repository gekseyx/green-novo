// Общие типы API. Типы конкретных модулей команды держат в своих feature-папках.

export type UserRole = "admin" | "teacher" | "student";

export interface ResponsibleTeacher {
  username: string;
  name: string | null;
}

/** Контекст роли: школа/класс/ответственный (см. раздел «Профиль»). */
export interface UserProfile {
  school: string | null;
  school_class: string | null;
  responsible: ResponsibleTeacher | null;
}

export interface User {
  id: string;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  role: UserRole;
  role_display: string;
  profile: UserProfile;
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

/** Класс в форме регистрации учеников (учитель). */
export interface TeacherClass {
  id: string;
  name: string;
  school_name: string;
}

/** Публичные данные класса из ссылки регистрации. */
export interface StudentRegistrationClass {
  class_id: string;
  class_name: string;
  school_name: string;
}

/** Результат регистрации школьника. */
export interface StudentRegistrationResult {
  username: string;
  class_name: string;
  school_name: string;
}
