import {
  IonBadge, IonButton, IonButtons, IonContent, IonHeader, IonIcon, IonItem, IonLabel, IonList,
  IonListHeader, IonPage, IonSegment, IonSegmentButton, IonSelect, IonSelectOption, IonSpinner, IonToolbar, useIonViewWillEnter,
} from "@ionic/react";
import { useQuery } from "@tanstack/react-query";
import { addOutline } from "ionicons/icons";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";

import { SectionTitle } from "../../../shared/components/SectionTitle";
import { useAuthStore } from "../../../shared/stores/auth";
import { fetchPlants, fetchReferences } from "../api";
import { PlantError, publicationLabels, StatusBadge } from "../presentation";

export function PlantsPage() {
  const user = useAuthStore((state) => state.user);
  const staff = user?.role === "teacher" || user?.role === "admin";
  const canCreate = user?.role === "teacher" ? user.profile.schools.length > 0
    : user?.role === "student" && user.profile.classes.length > 0;
  const [params, setParams] = useSearchParams();
  const requestedMode = params.get("view");
  const mode = staff && (requestedMode === "pending" || requestedMode === "archive") ? requestedMode : "active";
  const [statusId, setStatusId] = useState<number | "all">("all");
  const [limit, setLimit] = useState(20);
  const plants = useQuery({
    networkMode: "always",
    queryKey: ["plants", user?.id, "list", mode],
    queryFn: ({ signal }) => fetchPlants(mode, signal),
    enabled: !!user,
  });
  const references = useQuery({
    networkMode: "always",
    queryKey: ["plants", user?.id, "references"], queryFn: ({ signal }) => fetchReferences(signal), enabled: !!user,
  });
  useIonViewWillEnter(() => {
    if (user) { void plants.refetch(); void references.refetch(); }
  }, [user, plants.refetch, references.refetch]);
  const filtered = plants.data?.filter((plant) => statusId === "all" || plant.status.id === statusId) ?? [];

  return (
    <IonPage>
      <IonHeader>
        <IonToolbar color="primary">
          <SectionTitle title="Растения школы" />
          {canCreate && <IonButtons slot="end">
            <IonButton fill="clear" color="light" routerLink="/plants/new" aria-label="Добавить растение" title="Добавить растение">
              <IonIcon aria-hidden="true" slot="icon-only" icon={addOutline} />
            </IonButton>
          </IonButtons>}
        </IonToolbar>
      </IonHeader>
      <IonContent className="ion-padding">
        <div className="plant-actions">
          <IonButton fill="outline" routerLink="/map">Зелёная карта города</IonButton>
          <IonButton fill="outline" routerLink="/plants/requests">Заявки</IonButton>
        </div>
        {staff && (
          <IonSegment className="plant-view-segment" value={mode} onIonChange={(event) => {
            setParams(event.detail.value === "active" ? {} : { view: String(event.detail.value) });
            setLimit(20);
          }}>
            <IonSegmentButton value="active"><IonLabel>Активные</IonLabel></IonSegmentButton>
            <IonSegmentButton value="pending"><IonLabel>Модерация</IonLabel></IonSegmentButton>
            <IonSegmentButton value="archive"><IonLabel>Архив</IonLabel></IonSegmentButton>
          </IonSegment>
        )}
        <IonList inset>
          <IonItem>
            <IonSelect aria-label="Состояние растения" interface="popover" value={statusId}
              disabled={!references.data || references.isError} onIonChange={(event) => { setStatusId(event.detail.value); setLimit(20); }}>
              <IonSelectOption value="all">Все состояния</IonSelectOption>
              {references.data?.statuses.map((status) => <IonSelectOption key={status.id} value={status.id}>{status.name}</IonSelectOption>)}
            </IonSelect>
          </IonItem>
        </IonList>
        {references.isError && <PlantError error={references.error} retry={() => void references.refetch()} />}
        {plants.isPending && <div role="status"><IonSpinner name="crescent" aria-label="Загрузка растений" /></div>}
        {plants.isError && <PlantError error={plants.error} retry={() => void plants.refetch()} />}
        {!plants.isError && plants.data && (
          <>
            <IonList inset>
              <IonListHeader><IonLabel>Найдено: {filtered.length}</IonLabel></IonListHeader>
              {filtered.slice(0, limit).map((plant) => (
                <IonItem key={plant.id} button detail routerLink={`/plants/${plant.id}`}>
                  <IonLabel className="ion-text-wrap">
                    <h2>{plant.name} · №{plant.id}</h2>
                    <p>{plant.species?.name ?? "Вид не подтверждён"} · {plant.phenophase?.name ?? "Фенофаза не указана"}</p>
                    <p>{plant.school.name}</p>
                    <StatusBadge status={plant.status} />{" "}
                    <IonBadge color={plant.publication_status === "published" ? "success" : "medium"}>{publicationLabels[plant.publication_status]}</IonBadge>
                    {plant.archived_at && <> <IonBadge color="medium">В архиве</IonBadge></>}
                  </IonLabel>
                </IonItem>
              ))}
            </IonList>
            {filtered.length === 0 && <p>{statusId !== "all" ? "Растений с таким состоянием нет." : mode === "pending" ? "Очередь модерации пуста." : mode === "archive" ? "Архив пуст." : "Пока нет растений. Добавьте первое растение."}</p>}
            {filtered.length > limit && <IonButton expand="block" fill="outline" onClick={() => setLimit(limit + 20)}>Показать ещё</IonButton>}
          </>
        )}
      </IonContent>
    </IonPage>
  );
}
