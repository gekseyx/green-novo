import axios from "axios";

import { api, tokens } from "./client";
import type {
  StudentRegistrationClass,
  StudentRegistrationResult,
  TeacherClass,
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

// Регистрация учеников: ссылку строит учитель от UUID класса (unguessable),
// публичные вызовы — через чистый axios без токена.

export async function fetchTeacherClasses(): Promise<TeacherClass[]> {
  const { data } = await api.get<TeacherClass[]>("/auth/teacher/classes/");
  return data;
}

export async function fetchRegistrationClass(classId: string): Promise<StudentRegistrationClass> {
  const { data } = await axios.get<StudentRegistrationClass>(
    `/api/v1/auth/student-registration/class/${classId}/`,
  );
  return data;
}

export async function registerStudent(
  classId: string,
  password: string,
): Promise<StudentRegistrationResult> {
  const { data } = await axios.post<StudentRegistrationResult>(
    "/api/v1/auth/student-registration/",
    { class_id: classId, password },
  );
  return data;
}
