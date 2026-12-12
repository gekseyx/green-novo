// Общие типы API. Типы конкретных модулей команды держат в своих feature-папках.

export type UserRole = "admin" | "teacher" | "student";

/** Статус модерации учителя (см. docs/05-data-model.md). */
export type ModerationStatus = "pending" | "approved" | "rejected";

/** Краткое представление пользователя во вложенных полях API. */
export interface UserRef {
  user_id: number;
  username: string;
  name: string | null;
}

/** Класс/группа школьника со школой и учителем класса. */
export interface StudentClassRef {
  id: string;
  name: string;
  school: { id: string; name: string };
  teacher: UserRef | null;
}

/** Школа учителя с признаком «ответственный». */
export interface TeacherSchoolRef {
  id: string;
  name: string;
  is_responsible: boolean;
}

/** Контекст роли (разделы «Профиль», «Школы»). */
export interface UserProfile {
  classes: StudentClassRef[];
  schools: TeacherSchoolRef[];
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

export type PlantPublicationStatus = "draft" | "pending" | "published";

export interface PlantSpecies {
  id: number;
  name: string;
  latin_name: string;
  watering_note: string;
  watering_interval_days: number | null;
  watering_norm_ml: number | null;
  watering_time: string | null;
  group_and_form: string;
  risks: string;
  safety: string;
  mesozone_codes: string;
}

export interface PlantStatus {
  id: number;
  name: string;
  color: string;
  order: number;
}

export interface PlantPhenophase {
  id: number;
  name: string;
  order: number;
}

export interface PlantPhoto {
  id: number;
  file: string;
  thumbnail: string;
  taken_at: string | null;
  has_children: boolean;
  consent: boolean;
  created_at: string;
  archived_at: string | null;
}

export interface Plant {
  id: number;
  school: { id: string; name: string };
  project: { id: number; name: string } | null;
  species: PlantSpecies | null;
  status: PlantStatus;
  phenophase: PlantPhenophase | null;
  responsible_user: UserRef | null;
  photos: PlantPhoto[];
  name: string;
  place_description: string;
  planting_date: string;
  last_watering_at: string | null;
  last_pruning_at: string | null;
  last_fertilizing_at: string | null;
  latitude: number;
  longitude: number;
  soil_type: string;
  soil_moisture_target_percent: number | null;
  use_weather_forecast: boolean;
  publication_status: PlantPublicationStatus;
  created_at: string;
  updated_at: string;
  archived_at: string | null;
}

export interface PlantWrite {
  name: string;
  species_id: number | null;
  status_id: number;
  phenophase_id: number | null;
  place_description: string;
  planting_date: string;
  last_pruning_at: string | null;
  latitude: number;
  longitude: number;
  soil_type: string;
  soil_moisture_target_percent: number | null;
  use_weather_forecast: boolean;
}

export type PlantRequestType = "new_species" | "correction" | "replacement" | "watering_cancel";
export type PlantRequestStatus = "pending" | "approved" | "rejected";

export interface PlantRequest {
  id: number;
  type: PlantRequestType;
  school: number;
  plant: number | null;
  new_plant: number | null;
  proposed_species: string;
  photo_file: string | null;
  problem_description: string;
  author_role: UserRole;
  curator_role: UserRole | null;
  status: PlantRequestStatus;
  resolved_at: string | null;
  decision_reason?: string;
  created_at: string;
  updated_at: string;
  archived_at: string | null;
}

export interface PlantRequestWrite {
  type: "new_species" | "correction" | "replacement";
  plant?: number;
  proposed_species?: string;
  problem_description: string;
  photo_file?: File;
}

export interface PlantHistoryEntry {
  id: number;
  object_type: "plant";
  object_id: number;
  field: string;
  old_value: string;
  new_value: string;
  user_role: UserRole;
  created_at: string;
}

export interface PublicMapPlant {
  id: number;
  name: string;
  latitude: number;
  longitude: number;
  status: { name: string; color: string };
  species: { name: string } | null;
  school: { name: string };
}

export interface PublicPlantPhoto {
  id: number;
  file: string;
  thumbnail: string;
  taken_at: string | null;
  created_at: string;
}

export interface PublicPlantDetail extends PublicMapPlant {
  place_description: string;
  photos: PublicPlantPhoto[];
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
  invite_uuid: string;
  name: string;
  school_name: string;
}

/** Публичные данные класса из ссылки регистрации. */
export interface StudentRegistrationClass {
  invite_uuid: string;
  class_name: string;
  school_name: string;
}

/** Результат регистрации школьника. */
export interface StudentRegistrationResult {
  username: string;
  class_name: string;
  school_name: string;
}

/** Решение модерации по учителю (кто, когда, почему). */
export interface TeacherDecision {
  outcome: "approved" | "rejected";
  at: string;
  by: UserRef | null;
  reason?: string | null;
}

/** Учитель в разделах «Преподаватели» и в карточке школы. */
export interface TeacherListItem {
  id: number;
  username: string;
  first_name: string;
  last_name: string;
  email: string | null;
  moderation_status: ModerationStatus;
  email_verified: boolean;
  date_joined: string;
  schools: { id: string; name: string }[];
  classes: { id: string; name: string; school: string }[];
  decision: TeacherDecision | null;
  can_moderate: boolean;
}

/** Школа в списке раздела «Школы». */
export interface SchoolListItem {
  id: string;
  name: string;
  responsible: UserRef | null;
  teachers_count: number;
  classes_count: number;
  can_edit: boolean;
}

/** Школа в публичном справочнике (выбор при регистрации учителя). */
export interface SchoolDirectoryItem {
  id: string;
  name: string;
}

export interface SchoolTeacherItem {
  user_id: number;
  username: string;
  name: string | null;
  moderation_status: ModerationStatus;
  is_responsible: boolean;
}

export interface SchoolClassItem {
  id: string;
  invite_uuid: string;
  name: string;
  teacher: UserRef | null;
  can_edit: boolean;
  can_invite: boolean;
}

/** Карточка школы (раздел «Школы»). */
export interface SchoolDetail {
  id: string;
  name: string;
  responsible: UserRef | null;
  can_edit: boolean;
  can_manage_responsible: boolean;
  teachers: SchoolTeacherItem[];
  classes: SchoolClassItem[];
}

/** Результат подключения ученика к классу по ссылке. */
export interface JoinClassResult {
  status: "joined" | "already";
  invite_uuid: string;
  class_name: string;
  school_name: string;
}

/** Результат заявки учителя. */
export interface TeacherRegistrationResult {
  username: string;
  school_name: string;
  moderation_status: ModerationStatus;
}
