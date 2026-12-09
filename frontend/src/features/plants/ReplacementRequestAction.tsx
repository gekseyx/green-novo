import { IonButton, IonNote, IonSpinner, useIonViewWillEnter } from "@ionic/react";
import { useQuery } from "@tanstack/react-query";

import { useAuthStore } from "../../shared/stores/auth";
import { fetchPlantRequests } from "./api";
import { PlantError } from "./presentation";

export function ReplacementRequestAction({ plantId }: { plantId: number }) {
  const user = useAuthStore((state) => state.user);
  const allowed = user?.role === "teacher" || user?.role === "student";
  const requests = useQuery({
    queryKey: ["plant-requests", user?.id, "pending"],
    queryFn: ({ signal }) => fetchPlantRequests(false, "pending", signal),
    enabled: allowed, networkMode: "always",
  });
  useIonViewWillEnter(() => { if (allowed) void requests.refetch(); }, [allowed, requests.refetch]);
  if (!allowed) return null;
  const pending = requests.data?.some((item) => item.type === "replacement" && item.plant === plantId);
  return <div>
    {requests.isPending && <IonSpinner aria-label="Проверка заявок на замену" />}
    {requests.isError && <PlantError error={requests.error} retry={() => void requests.refetch()} />}
    {!requests.isError && requests.data && (pending ?
      <IonNote>Заявка на замену уже рассматривается.</IonNote> :
      <IonButton fill="outline" routerLink={`/plants/requests/new?type=replacement&plant=${plantId}`}>Запросить замену растения</IonButton>)}
  </div>;
}
