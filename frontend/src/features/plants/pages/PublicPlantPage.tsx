import {
  IonButton, IonButtons, IonContent, IonHeader, IonPage, IonSpinner, IonToolbar, useIonViewWillEnter,
} from "@ionic/react";
import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";

import { SectionTitle } from "../../../shared/components/SectionTitle";
import { fetchPublicPlant, hasValidCoordinates } from "../publicApi";
import { PublicPlantError, PublicPlantStatus } from "../publicPresentation";
import "../public-map.css";

export function PublicPlantPage() {
  const { id: rawId } = useParams();
  const id = Number(rawId);
  const validId = !!rawId && /^\d+$/.test(rawId) && Number.isSafeInteger(id) && id > 0;
  const query = useQuery({
    queryKey: ["public", "plants", "detail", id],
    queryFn: ({ signal }) => fetchPublicPlant(id, signal),
    enabled: validId, networkMode: "always", retry: false,
  });
  useIonViewWillEnter(() => { if (validId) void query.refetch(); }, [validId, query.refetch]);
  const plant = query.data;
  const mainPhoto = plant?.photos[0];

  return <IonPage>
    <IonHeader>
      <IonToolbar color="primary">
        <SectionTitle title="Растение" />
        <IonButtons slot="end"><IonButton routerLink="/map" routerDirection="back">На карту</IonButton></IonButtons>
      </IonToolbar>
    </IonHeader>
    <IonContent className="ion-padding">
      <div className="public-plant-detail">
        {!validId && <p role="alert">Растение не найдено или недоступно для публикации.</p>}
        {validId && query.isPending && <div role="status"><IonSpinner name="crescent" /> Загрузка растения…</div>}
        {query.isError && <PublicPlantError error={query.error} retry={() => void query.refetch()} />}
        {!query.isError && plant && <>
          <p className="public-plant-caption">Публичная карточка</p>
          <h1>{plant.name}</h1>
          <PublicPlantStatus status={plant.status} />
          {mainPhoto && <figure className="public-plant-photo">
            <img src={mainPhoto.thumbnail} alt={`Фотография растения «${plant.name}»`} loading="lazy" />
          </figure>}
          <dl>
            <dt>Вид</dt><dd>{plant.species?.name ?? "Вид не подтверждён"}</dd>
            <dt>Школа</dt><dd>{plant.school.name}</dd>
            <dt>Место</dt><dd>{plant.place_description || "Описание места не указано"}</dd>
            <dt>Координаты</dt><dd>{hasValidCoordinates(plant)
              ? `${plant.latitude.toFixed(6)}, ${plant.longitude.toFixed(6)}` : "Координаты не указаны"}</dd>
          </dl>
        </>}
      </div>
    </IonContent>
  </IonPage>;
}
