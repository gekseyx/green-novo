import {
  IonButton, IonButtons, IonContent, IonHeader, IonPage, IonSpinner, IonToolbar, useIonViewWillEnter,
} from "@ionic/react";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { CircleMarker, Popup } from "react-leaflet";
import { Link } from "react-router-dom";

import { MapView } from "../../../shared/components/MapView";
import { SectionTitle } from "../../../shared/components/SectionTitle";
import { fetchPublicMap, hasValidCoordinates, publicStatusColor } from "../publicApi";
import { PublicPlantError, PublicPlantStatus } from "../publicPresentation";
import "../public-map.css";

export function PublicMapPage() {
  const [tileError, setTileError] = useState(false);
  const [mapVersion, setMapVersion] = useState(0);
  const query = useQuery({
    queryKey: ["public", "plants", "map"],
    queryFn: ({ signal }) => fetchPublicMap(signal),
    networkMode: "always", retry: false,
  });
  useIonViewWillEnter(() => { void query.refetch(); }, [query.refetch]);
  const plants = query.data?.filter(hasValidCoordinates) ?? [];
  const hiddenCount = (query.data?.length ?? 0) - plants.length;
  const statuses = [...new Map(plants.map((plant) => [
    `${plant.status.name}:${publicStatusColor(plant.status.color)}`, plant.status,
  ])).values()];

  return <IonPage>
    <IonHeader>
      <IonToolbar color="primary">
        <SectionTitle title="Зелёная карта" />
        <IonButtons slot="end"><IonButton routerLink="/plants">В кабинет</IonButton></IonButtons>
      </IonToolbar>
    </IonHeader>
    <IonContent>
      <div className="public-map-page ion-padding">
        <h1>Растения Новороссийска</h1>
        <p>Открытая карта растений школ. Нажмите на метку, чтобы узнать больше. Вход не нужен.</p>
        {query.isPending && <div role="status"><IonSpinner name="crescent" /> Загрузка карты…</div>}
        {query.isError && <PublicPlantError error={query.error} retry={() => void query.refetch()} />}
        {!query.isError && query.data && <>
          <p role="status">{plants.length ? `На карте: ${plants.length}` : "Пока нет опубликованных растений с координатами."}</p>
          {hiddenCount > 0 && <p>Без корректных координат: {hiddenCount}. Эти растения не показаны на карте.</p>}
          <div className="public-map-legend" aria-label="Состояния растений">
            {statuses.map((status) => <PublicPlantStatus key={`${status.name}:${status.color}`} status={status} />)}
          </div>
          <section aria-label="Карта растений Новороссийска">
            <MapView key={mapVersion} className="public-plant-map" onTileError={() => setTileError(true)}>
              {plants.map((plant) => <CircleMarker key={plant.id} center={[plant.latitude, plant.longitude]} radius={9}
                pathOptions={{ color: "#243b33", weight: 2, fillColor: publicStatusColor(plant.status.color), fillOpacity: 0.95 }}>
                <Popup>
                  <div className="public-plant-popup">
                    <strong>{plant.name}</strong>
                    <p>{plant.species?.name ?? "Вид не подтверждён"}</p>
                    <p>{plant.school.name}</p>
                    <PublicPlantStatus status={plant.status} />
                    <Link to={`/public/plants/${plant.id}`}>Открыть карточку</Link>
                  </div>
                </Popup>
              </CircleMarker>)}
            </MapView>
          </section>
          {tileError && <div role="status">
            <p>Не удалось загрузить часть карты OpenStreetMap. Метки и список растений доступны.</p>
            <IonButton fill="outline" onClick={() => { setTileError(false); setMapVersion((version) => version + 1); }}>
              Повторить загрузку карты
            </IonButton>
          </div>}
          {plants.length > 0 && <details className="public-map-list">
            <summary>Растения списком ({plants.length})</summary>
            <ul>{plants.map((plant) => <li key={plant.id}>
              <Link to={`/public/plants/${plant.id}`}>{plant.name}</Link> — {plant.school.name}
            </li>)}</ul>
          </details>}
        </>}
      </div>
    </IonContent>
  </IonPage>;
}
