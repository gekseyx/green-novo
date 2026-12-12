import {
  IonButton, IonButtons, IonContent, IonHeader, IonPage, IonSpinner, IonToolbar, useIonViewWillEnter, useIonViewWillLeave,
} from "@ionic/react";
import { useQuery } from "@tanstack/react-query";
import type { Feature, FeatureCollection, Point } from "geojson";
import { type GeoJSONSource, LngLatBounds, type MapLibreMap, Popup } from "maplibre-gl";
import { useEffect, useRef, useState } from "react";
import { createRoot, type Root } from "react-dom/client";
import { Link, useNavigate } from "react-router-dom";

import { MapView } from "../../../shared/components/MapView";
import { SectionTitle } from "../../../shared/components/SectionTitle";
import { fetchPublicMap, hasValidCoordinates, publicStatusColor } from "../publicApi";
import { PublicPlantError, PublicPlantStatus } from "../publicPresentation";
import "../public-map.css";

/** Свойства фичи GeoJSON: из них собирается содержимое попапа. */
interface PlantPinProperties {
  name: string;
  species: string;
  school: string;
  /** Валидированный цвет маркера (publicStatusColor) для paint ["get", "color"]. */
  color: string;
  statusName: string;
  statusColor: string;
  url: string;
}

const PLANTS_SOURCE = "plants";
const PLANTS_LAYER = "plants-points";

function PlantPopupCard({ properties, onOpen }: { properties: PlantPinProperties; onOpen: () => void }) {
  return <div className="public-plant-popup">
    <strong>{properties.name}</strong>
    <p>{properties.species}</p>
    <p>{properties.school}</p>
    <PublicPlantStatus status={{ name: properties.statusName, color: properties.statusColor }} />
    <a href={properties.url} onClick={(event) => { event.preventDefault(); onOpen(); }}>
      Открыть карточку
    </a>
  </div>;
}

export function PublicMapPage() {
  const [tileError, setTileError] = useState(false);
  const [mapVersion, setMapVersion] = useState(0);
  const [map, setMap] = useState<MapLibreMap | null>(null);
  const popupRef = useRef<{ popup: Popup; root: Root } | null>(null);
  const navigate = useNavigate();
  const query = useQuery({
    queryKey: ["public", "plants", "map"],
    queryFn: ({ signal }) => fetchPublicMap(signal),
    networkMode: "always", retry: false,
  });
  useIonViewWillEnter(() => { void query.refetch(); }, [query.refetch]);
  useIonViewWillLeave(() => { popupRef.current?.popup.remove(); });
  const plants = query.data?.filter(hasValidCoordinates) ?? [];
  const hiddenCount = (query.data?.length ?? 0) - plants.length;
  const statuses = [...new Map(plants.map((plant) => [
    `${plant.status.name}:${publicStatusColor(plant.status.color)}`, plant.status,
  ])).values()];

  // Слой растений: обновляем данные источника, а обработчики навешиваем один раз.
  useEffect(() => {
    if (!map) return;
    const collection: FeatureCollection<Point, PlantPinProperties> = {
      type: "FeatureCollection",
      features: plants.map((plant): Feature<Point, PlantPinProperties> => ({
        type: "Feature",
        geometry: { type: "Point", coordinates: [plant.longitude, plant.latitude] },
        properties: {
          name: plant.name,
          species: plant.species?.name ?? "Вид не подтверждён",
          school: plant.school.name,
          // Цвет маркера для paint-выражения ["get", "color"] слоя circle.
          color: publicStatusColor(plant.status.color),
          statusName: plant.status.name,
          statusColor: plant.status.color,
          url: `/public/plants/${plant.id}`,
        },
      })),
    };
    const source = map.getSource(PLANTS_SOURCE);
    if (!source) {
      map.addSource(PLANTS_SOURCE, { type: "geojson", data: collection });
      map.addLayer({
        id: PLANTS_LAYER, type: "circle", source: PLANTS_SOURCE,
        paint: {
          "circle-radius": 9,
          "circle-color": ["get", "color"],
          "circle-opacity": 0.95,
          "circle-stroke-color": "#243b33",
          "circle-stroke-width": 2,
        },
      });
      map.on("mouseenter", PLANTS_LAYER, () => { map.getCanvas().style.cursor = "pointer"; });
      map.on("mouseleave", PLANTS_LAYER, () => { map.getCanvas().style.cursor = ""; });
      map.on("click", PLANTS_LAYER, (event) => {
        const feature = event.features?.[0];
        if (!feature?.geometry || feature.geometry.type !== "Point") return;
        const properties = feature.properties as PlantPinProperties;
        popupRef.current?.popup.remove();
        const holder = document.createElement("div");
        // Попап живёт вне React-дерева, поэтому контент монтируем отдельным root.
        const [lng, lat] = feature.geometry.coordinates;
        const popup = new Popup({ maxWidth: "280px" })
          .setLngLat([lng, lat])
          .setDOMContent(holder)
          .addTo(map);
        const root = createRoot(holder);
        root.render(<PlantPopupCard properties={properties} onOpen={() => { popup.remove(); navigate(properties.url); }} />);
        popup.on("close", () => root.unmount());
        popupRef.current = { popup, root };
      });
    } else {
      (source as GeoJSONSource).setData(collection);
    }
    // Метки важнее стартового фолбэка: вписываем все растения в кадр.
    if (plants.length > 0) {
      const bounds = new LngLatBounds();
      for (const plant of plants) bounds.extend([plant.longitude, plant.latitude]);
      map.fitBounds(bounds, { padding: 60, maxZoom: 13 });
    }
  }, [map, plants]);

  return <IonPage>
    <IonHeader>
      <IonToolbar color="primary">
        <SectionTitle title="Зелёная карта" />
        <IonButtons slot="end"><IonButton routerLink="/plants">В кабинет</IonButton></IonButtons>
      </IonToolbar>
    </IonHeader>
    <IonContent className="ion-padding">
      <div className="public-map-page">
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
            <MapView key={mapVersion} className="public-plant-map" geolocate={false} onReady={setMap} onTileError={() => setTileError(true)} />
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
