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
