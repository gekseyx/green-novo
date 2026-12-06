import axios from "axios";

import { api, tokens } from "./client";
import type {
  JoinClassResult,
  SchoolDetail,
  SchoolDirectoryItem,
  SchoolListItem,
  StudentRegistrationClass,
  StudentRegistrationResult,
  TeacherClass,
  TeacherListItem,
  TeacherRegistrationResult,
  User,
} from "./types";

// Логин/refresh идут через чистый axios (не через api-инстанс), чтобы
// интерцептор 401 не пытался refresh-ить при неверных учётных данных.

export async function login(username: string, password: string): Promise<void> {
  const { data } = await axios.post("/api/v1/auth/token/", { username, password });
  tokens.set(data.access, data.refresh);
}

export async function fetchMe(): Promise<User> {
  const { data } = await axios.get<User>("/api/v1/auth/me/", {
    headers: { Authorization: `Bearer ${tokens.access}` },
  });
  return data;
}

export function logout(): void {
  tokens.clear();
}

// Регистрация учеников: ссылку строит учитель от invite_uuid класса (unguessable),
// публичные вызовы — через чистый axios без токена.

export async function fetchTeacherClasses(): Promise<TeacherClass[]> {
  const { data } = await api.get<TeacherClass[]>("/auth/teacher/classes/");
  return data;
}

export async function fetchRegistrationClass(inviteUuid: string): Promise<StudentRegistrationClass> {
  const { data } = await axios.get<StudentRegistrationClass>(
    `/api/v1/auth/student-registration/class/${inviteUuid}/`,
  );
  return data;
}

export async function registerStudent(
  inviteUuid: string,
  password: string,
): Promise<StudentRegistrationResult> {
  const { data } = await axios.post<StudentRegistrationResult>(
    "/api/v1/auth/student-registration/",
    { invite_uuid: inviteUuid, password },
  );
  return data;
}

/** Подключение авторизованного ученика к классу по ссылке (SC-06). */
export async function joinClass(inviteUuid: string): Promise<JoinClassResult> {
  const { data } = await api.post<JoinClassResult>("/auth/student-registration/join/", {
    invite_uuid: inviteUuid,
  });
  return data;
}

// Раздел «Преподаватели»: список, карточка, решения модерации (SC-01).

export async function fetchTeachers(
  params: { status?: string; search?: string; scope?: string } = {},
): Promise<TeacherListItem[]> {
  const { data } = await api.get<TeacherListItem[]>("/auth/teachers/", { params });
  return data;
}

export async function fetchTeacher(id: number): Promise<TeacherListItem> {
  const { data } = await api.get<TeacherListItem>(`/auth/teachers/${id}/`);
  return data;
}

export async function approveTeacher(id: number): Promise<TeacherListItem> {
  const { data } = await api.post<TeacherListItem>(`/auth/teachers/${id}/approve/`);
  return data;
}

export async function rejectTeacher(id: number, reason = ""): Promise<TeacherListItem> {
  const { data } = await api.post<TeacherListItem>(`/auth/teachers/${id}/reject/`, { reason });
  return data;
}

// Заявка учителя (публичная форма): школа выбирается из публичного справочника.

export async function fetchSchoolDirectory(): Promise<SchoolDirectoryItem[]> {
  const { data } = await axios.get<SchoolDirectoryItem[]>("/api/v1/auth/schools/directory/");
  return data;
}

export async function registerTeacher(payload: {
  email: string;
  first_name: string;
  last_name: string;
  password: string;
  school_id: string;
}): Promise<TeacherRegistrationResult> {
  const { data } = await axios.post<TeacherRegistrationResult>(
    "/api/v1/auth/teacher-registration/",
    payload,
  );
  return data;
}

// Раздел «Школы»: список, карточка, учителя, классы/группы (SC-02, SC-03, SC-04).

export async function fetchSchools(): Promise<SchoolListItem[]> {
  const { data } = await api.get<SchoolListItem[]>("/auth/schools/");
  return data;
}

export async function createSchool(name: string): Promise<SchoolListItem> {
  const { data } = await api.post<SchoolListItem>("/auth/schools/", { name });
  return data;
}

export async function fetchSchool(id: string): Promise<SchoolDetail> {
  const { data } = await api.get<SchoolDetail>(`/auth/schools/${id}/`);
  return data;
}

export async function updateSchool(
  id: string,
  payload: { name?: string; responsible_teacher_id?: number },
): Promise<void> {
  await api.patch(`/auth/schools/${id}/`, payload);
}

export async function attachTeacher(schoolId: string, teacherId: number): Promise<void> {
  await api.post(`/auth/schools/${schoolId}/teachers/${teacherId}/`);
}

export async function detachTeacher(schoolId: string, teacherId: number): Promise<void> {
  await api.delete(`/auth/schools/${schoolId}/teachers/${teacherId}/`);
}

export async function createClass(
  schoolId: string,
  payload: { name: string; teacher_id?: number },
): Promise<void> {
  await api.post(`/auth/schools/${schoolId}/classes/`, payload);
}

export async function updateClass(
  classId: string,
  payload: { name?: string; teacher_id?: number | null },
): Promise<void> {
  await api.patch(`/auth/classes/${classId}/`, payload);
}

export async function archiveClass(classId: string): Promise<void> {
  await api.post(`/auth/classes/${classId}/archive/`);
}
