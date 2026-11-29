import axios from "axios";

import { tokens } from "./client";
import type { User } from "./types";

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
