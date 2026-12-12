import { create } from "zustand";

import { tokens } from "../api/client";
import { queryClient } from "../api/queryClient";
import { fetchMe, login as apiLogin, logout as apiLogout } from "../api/auth";
import type { User } from "../api/types";

type AuthStatus = "loading" | "authed" | "guest";

/**
 * Клиентское состояние авторизации (Zustand).
 * Токены живут в localStorage (shared/api/client.ts), профиль — здесь.
 */
interface AuthState {
  user: User | null;
  status: AuthStatus;
  bootstrap: () => Promise<void>;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  status: "loading",

  bootstrap: async () => {
    if (!tokens.access) {
      set({ status: "guest" });
      return;
    }
    try {
      set({ user: await fetchMe(), status: "authed" });
    } catch {
      apiLogout();
      set({ user: null, status: "guest" });
    }
  },

  login: async (username, password) => {
    await apiLogin(username, password);
    set({ user: await fetchMe(), status: "authed" });
  },

  logout: () => {
    apiLogout();
    queryClient.clear();
    set({ user: null, status: "guest" });
  },
}));
