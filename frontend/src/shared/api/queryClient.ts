import { QueryClient } from "@tanstack/react-query";

/** Единый клиент TanStack Query для серверного состояния всех модулей. */
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 30_000,
    },
  },
});
