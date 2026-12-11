import { useQuery } from "@tanstack/react-query";
import { useAuthStore } from "../../shared/stores/auth";
import { fetchAllSchedules } from "./api";

export function useSchedules() {
  const userId = useAuthStore((state) => state.user?.id);
  return useQuery({
    queryKey: ["watering-schedules", userId],
    queryFn: ({ signal }) => fetchAllSchedules(signal),
    enabled: Boolean(userId),
    refetchInterval: 60_000,
  });
}
