import axios, {
  AxiosError,
  AxiosHeaders,
  type AxiosRequestConfig,
  type RawAxiosHeaders,
} from "axios";

// Токены хранятся в localStorage. Владелец блока auth: shared/ — командам
// менять авторизационную логику не нужно, она уже подключена в api-клиенте.

const ACCESS_KEY = "gn_access";
const REFRESH_KEY = "gn_refresh";

export const tokens = {
  get access(): string | null {
    return localStorage.getItem(ACCESS_KEY);
  },
  get refresh(): string | null {
    return localStorage.getItem(REFRESH_KEY);
  },
  set(access: string, refresh?: string | null): void {
    localStorage.setItem(ACCESS_KEY, access);
    if (refresh) localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear(): void {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
};

export const api = axios.create({ baseURL: "/api/v1" });

api.interceptors.request.use((config) => {
  const access = tokens.access;
  if (access) config.headers.Authorization = `Bearer ${access}`;
  return config;
});

let refreshing: Promise<string | null> | null = null;

async function refreshAccessToken(): Promise<string | null> {
  if (!tokens.refresh) return null;
  try {
    const { data } = await axios.post("/api/v1/auth/token/refresh/", {
      refresh: tokens.refresh,
    });
    tokens.set(data.access);
    return data.access as string;
  } catch {
    tokens.clear();
    return null;
  }
}

function redirectToLogin(): void {
  tokens.clear();
  window.location.href = "/login";
}

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const original = error.config as (AxiosRequestConfig & { _retry?: boolean }) | undefined;
    const isAuthEndpoint = original?.url?.includes("/auth/token");

    if (error.response?.status === 401 && original && !original._retry && !isAuthEndpoint) {
      original._retry = true;
      refreshing ??= refreshAccessToken().finally(() => {
        refreshing = null;
      });
      const access = await refreshing;
      if (access) {
        const headers = AxiosHeaders.from((original.headers ?? {}) as RawAxiosHeaders);
        headers.set("Authorization", `Bearer ${access}`);
        original.headers = headers;
        return api.request(original);
      }
      redirectToLogin();
    }
    return Promise.reject(error);
  },
);
