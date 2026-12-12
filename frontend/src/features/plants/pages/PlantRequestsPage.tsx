import {
  IonBadge, IonButton, IonCard, IonCardContent, IonCardHeader, IonCardTitle, IonContent,
  IonHeader, IonLabel, IonNote, IonPage, IonSegment, IonSegmentButton, IonSelect,
  IonSelectOption, IonSpinner, IonTextarea, IonTitle, IonToolbar, useIonAlert, useIonViewWillEnter,
} from "@ionic/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";

import type { PlantRequest, PlantRequestStatus, PlantRequestType } from "../../../shared/api/types";
import { useAuthStore } from "../../../shared/stores/auth";
import { decidePlantRequest, fetchPlantRequests, fetchReferences } from "../api";
import { formatDate, PlantError } from "../presentation";

const typeLabels: Record<PlantRequestType, string> = {
  new_species: "Новый вид", correction: "Исправление вида",
  replacement: "Замена растения", watering_cancel: "Отмена полива",
};
const statusLabels = { pending: "На рассмотрении", approved: "Одобрена", rejected: "Отклонена" };

function RequestCard({ item }: { item: PlantRequest }) {
  const user = useAuthStore((state) => state.user);
  const queryClient = useQueryClient();
  const [confirm] = useIonAlert();
  const [speciesId, setSpeciesId] = useState<number>();
  const [approveReason, setApproveReason] = useState("");
  const [rejecting, setRejecting] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const submitting = useRef(false);
  const curator = user?.role === "admin" || (user?.role === "teacher" && user.profile.schools.some(
    (school) => Number(school.id) === item.school && school.is_responsible));
  const canDecide = curator && item.status === "pending";
  const needsSpecies = item.type === "new_species" || item.type === "correction";
  const references = useQuery({
    queryKey: ["plants", user?.id, "references"], queryFn: ({ signal }) => fetchReferences(signal),
    enabled: canDecide && needsSpecies, networkMode: "always",
  });
  const mutation = useMutation({
    mutationFn: (payload: { decision: "approve" | "reject"; reason: string }) => decidePlantRequest(
      item.id, payload.decision, { speciesId, reason: payload.reason },
    ),
    networkMode: "always", retry: false,
    onSuccess: async () => {
      setRejecting(false); setApproveReason(""); setRejectReason("");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["plant-requests", user?.id] }),
        queryClient.invalidateQueries({ queryKey: ["plants", user?.id], refetchType: "all" }),
      ]);
    },
    onSettled: () => { submitting.current = false; },
  });
  const decide = (decision: "approve" | "reject") => {
    const reason = decision === "approve" ? approveReason.trim() : rejectReason.trim();
    if (submitting.current || mutation.isPending || (decision === "reject" && !reason)) return;
    submitting.current = true; mutation.mutate({ decision, reason });
  };
  const submitReject = (event: FormEvent) => {
    event.preventDefault();
    decide("reject");
  };
  const approve = () => {
    if (item.type !== "replacement") { decide("approve"); return; }
    void confirm({ header: "Одобрить замену?", message: "Растение будет архивировано. Новое растение автоматически не создаётся.",
      buttons: [{ text: "Отмена", role: "cancel" }, { text: "Одобрить", handler: () => decide("approve") }] });
  };
  return <IonCard data-request-id={item.id}>
    <IonCardHeader><IonCardTitle>{typeLabels[item.type]} · №{item.id}</IonCardTitle></IonCardHeader>
    <IonCardContent>
      <IonBadge color={item.status === "approved" ? "success" : item.status === "rejected" ? "danger" : "medium"}>{statusLabels[item.status]}</IonBadge>
      <p>Создана: {formatDate(item.created_at)}</p>
      {item.resolved_at && <p>Решение: {formatDate(item.resolved_at)}</p>}
      {item.decision_reason && <p style={{ whiteSpace: "pre-wrap" }}>Причина решения: {item.decision_reason}</p>}
      {item.proposed_species && <p>Предложенный вид: {item.proposed_species}</p>}
      <p style={{ whiteSpace: "pre-wrap" }}>{item.problem_description}</p>
      {item.photo_file && <p>К заявке приложена фотография.</p>}
      {item.plant !== null && <IonButton fill="clear" routerLink={`/plants/${item.plant}`}>Растение №{item.plant}</IonButton>}
      {canDecide && <div className="space-y-2">
        {needsSpecies && <>
          <IonSelect label="Вид для одобрения" labelPlacement="stacked" value={speciesId ?? ""}
            disabled={mutation.isPending} cancelText="Отмена" okText="Выбрать"
            onIonChange={(event) => setSpeciesId(event.detail.value === "" ? undefined : Number(event.detail.value))}>
            <IonSelectOption value="">{item.proposed_species ? "Использовать предложенный вид" : "Выберите вид"}</IonSelectOption>
            {references.data?.species.map((species) => <IonSelectOption key={species.id} value={species.id}>{species.name}</IonSelectOption>)}
          </IonSelect>
          {references.isError && <PlantError error={references.error} retry={() => void references.refetch()} />}
        </>}
        <IonTextarea label="Комментарий к одобрению (необязательно)" labelPlacement="stacked" fill="outline"
          maxlength={500} autoGrow value={approveReason} disabled={mutation.isPending}
          onIonInput={(event) => setApproveReason(event.detail.value ?? "")} />
        <div>
          <IonButton onClick={approve} disabled={mutation.isPending || (needsSpecies && !item.proposed_species && speciesId === undefined)}>Одобрить</IonButton>
          <IonButton color="danger" fill="outline" disabled={mutation.isPending}
            onClick={() => { setRejecting(!rejecting); mutation.reset(); }}>
            {rejecting ? "Скрыть отклонение" : "Отклонить"}
          </IonButton>
        </div>
        {rejecting && <form onSubmit={submitReject} className="space-y-2">
          <IonTextarea label="Причина решения *" labelPlacement="stacked" fill="outline" required
            maxlength={500} autoGrow value={rejectReason} disabled={mutation.isPending}
            onIonInput={(event) => setRejectReason(event.detail.value ?? "")} />
          <IonNote className="block">Причина обязательна и будет видна в карточке заявки.</IonNote>
          <IonButton type="submit" expand="block" color="danger" disabled={!rejectReason.trim() || mutation.isPending}>Отклонить заявку</IonButton>
        </form>}
      </div>}
      {mutation.isError && <PlantError error={mutation.error} />}
    </IonCardContent>
  </IonCard>;
}

export function PlantRequestsPage() {
  const user = useAuthStore((state) => state.user);
  const curator = user?.role === "admin" || (user?.role === "teacher" && user.profile.schools.some((school) => school.is_responsible));
  const [scope, setScope] = useState<"mine" | "school">("mine");
  const [status, setStatus] = useState<PlantRequestStatus | "all">("all");
  const [limit, setLimit] = useState(20);
  const mine = user?.role !== "admin" && (!curator || scope === "mine");
  const requests = useQuery({
    queryKey: ["plant-requests", user?.id, "list", mine, status],
    queryFn: ({ signal }) => fetchPlantRequests(mine, status === "all" ? undefined : status, signal),
    enabled: !!user, networkMode: "always",
  });
  useIonViewWillEnter(() => { if (user) void requests.refetch(); }, [user, requests.refetch]);
  const canCreate = user?.role === "teacher" ? user.profile.schools.length > 0 : user?.role === "student" && user.profile.classes.length > 0;
  return <IonPage>
    <IonHeader><IonToolbar color="primary"><IonTitle>Заявки</IonTitle></IonToolbar></IonHeader>
    <IonContent><div className="mx-auto max-w-2xl">
      <div className="ion-padding">
        <IonButton fill="clear" routerLink="/plants" routerDirection="back">К растениям</IonButton>
        {canCreate && <IonButton fill="outline" routerLink="/plants/requests/new?type=new_species">Запросить новый вид</IonButton>}
        {curator && user?.role !== "admin" && <IonSegment value={scope} onIonChange={(event) => { setScope(event.detail.value === "school" ? "school" : "mine"); setLimit(20); }}>
          <IonSegmentButton value="mine"><IonLabel>Мои заявки</IonLabel></IonSegmentButton>
          <IonSegmentButton value="school"><IonLabel>Заявки школы</IonLabel></IonSegmentButton>
        </IonSegment>}
        <IonSelect label="Статус заявки" labelPlacement="stacked" value={status} cancelText="Отмена" okText="Выбрать"
          onIonChange={(event) => { setStatus(event.detail.value as PlantRequestStatus | "all"); setLimit(20); }}>
          <IonSelectOption value="all">Все статусы</IonSelectOption>
          {Object.entries(statusLabels).map(([value, label]) => <IonSelectOption key={value} value={value}>{label}</IonSelectOption>)}
        </IonSelect>
        <IonButton fill="clear" disabled={requests.isFetching} onClick={() => void requests.refetch()}>Обновить заявки</IonButton>
        <IonNote className="block">{mine ? "Мои заявки" : "Заявки доступных школ"}</IonNote>
      </div>
      {requests.isPending && <IonSpinner aria-label="Загрузка заявок" />}
      {requests.isError && <PlantError error={requests.error} retry={() => void requests.refetch()} />}
      {!requests.isError && requests.data?.length === 0 && <p className="ion-padding">Заявок пока нет.</p>}
      {!requests.isError && requests.data?.slice(0, limit).map((item) => <RequestCard key={`${user?.id}:${item.id}`} item={item} />)}
      {!requests.isError && (requests.data?.length ?? 0) > limit && <IonButton expand="block" fill="outline" onClick={() => setLimit(limit + 20)}>Показать ещё</IonButton>}
    </div></IonContent>
  </IonPage>;
}
