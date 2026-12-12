import {
  IonButton, IonButtons, IonContent, IonFooter, IonHeader, IonModal, IonNote, IonTitle, IonToolbar,
} from "@ionic/react";
import { Marker, type MapLibreMap, type MapMouseEvent } from "maplibre-gl";
import { useEffect, useRef, useState } from "react";

import { MapView } from "../../shared/components/MapView";
import "./plant-form.css";

type Coordinates = [number, number]; // [широта, долгота], как в API формы

function roundCoordinate(value: number): number {
  // 6 знаков после запятой — точность около 0,1 м; большей точности тап всё равно не даёт.
  return Number(value.toFixed(6));
}

function parseCoordinates(latitude: string, longitude: string): Coordinates | null {
  if (!latitude.trim() || !longitude.trim()) return null;
  const lat = Number(latitude);
  const lng = Number(longitude);
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null;
  if (lat < -90 || lat > 90 || lng < -180 || lng > 180) return null;
  return [lat, lng];
}

function CoordinatePickerBody({ initialPoint, onCancel, onSelect }: {
  initialPoint: Coordinates | null;
  onCancel: () => void;
  onSelect: (latitude: number, longitude: number) => void;
}) {
  const [map, setMap] = useState<MapLibreMap | null>(null);
  const [picked, setPicked] = useState<Coordinates | null>(initialPoint);
  const [tileError, setTileError] = useState(false);
  const markerRef = useRef<Marker | null>(null);

  // Тап по карте — единственный обязательный жест выбора. Маркер после этого
  // можно уточнить перетаскиванием.
  useEffect(() => {
    if (!map) return;
    const choosePoint = (event: MapMouseEvent) => {
      const position = event.lngLat.wrap();
      setPicked([roundCoordinate(position.lat), roundCoordinate(position.lng)]);
    };
    map.on("click", choosePoint);
    return () => { map.off("click", choosePoint); };
  }, [map]);

  useEffect(() => {
    if (!map) return;
    const canvas = map.getCanvas();
    canvas.style.cursor = "crosshair";
    return () => { canvas.style.cursor = ""; };
  }, [map]);

  useEffect(() => {
    if (!map) return;
    if (!picked) {
      markerRef.current?.remove();
      markerRef.current = null;
      return;
    }
    const [latitude, longitude] = picked;
    if (!markerRef.current) {
      const marker = new Marker({ color: "#2e8060", draggable: true });
      marker.on("dragend", () => {
        const position = marker.getLngLat().wrap();
        setPicked([roundCoordinate(position.lat), roundCoordinate(position.lng)]);
      });
      marker.setLngLat([longitude, latitude]).addTo(map);
      markerRef.current = marker;
    } else {
      markerRef.current.setLngLat([longitude, latitude]);
    }
  }, [map, picked]);

  useEffect(() => () => {
    markerRef.current?.remove();
    markerRef.current = null;
  }, []);

  return <>
    <IonHeader>
      <IonToolbar color="primary">
        <IonTitle>Точка на карте</IonTitle>
        <IonButtons slot="end">
          <IonButton onClick={onCancel}>Отмена</IonButton>
        </IonButtons>
      </IonToolbar>
    </IonHeader>
    {/* Карте нужна вся ширина модалки, поэтому осознанное исключение из правила ion-padding. */}
    <IonContent scrollY={false} className="coordinate-picker-content">
      <div className="coordinate-picker-layout">
        <div className="coordinate-picker-help">
          <IonNote>Коснитесь карты в месте посадки. Маркер можно перетащить для уточнения.</IonNote>
          {tileError && <IonNote color="warning">Часть тайлов карты не загрузилась, но точку всё равно можно выбрать.</IonNote>}
        </div>
        <MapView
          className="coordinate-picker-map"
          center={initialPoint ?? undefined}
          geolocate={!initialPoint}
          zoom={initialPoint ? 16 : 13}
          onReady={setMap}
          onTileError={() => setTileError(true)}
        />
        <div className="coordinate-picker-readout" role="status" aria-live="polite">
          {picked ? (
            <>
              <span>Широта: <strong>{picked[0].toFixed(6)}</strong></span>
              <span>Долгота: <strong>{picked[1].toFixed(6)}</strong></span>
            </>
          ) : "Точка пока не выбрана"}
        </div>
      </div>
    </IonContent>
    <IonFooter>
      <IonToolbar>
        <IonButtons slot="end">
          <IonButton fill="clear" color="medium" onClick={onCancel}>Отмена</IonButton>
          <IonButton disabled={!picked} onClick={() => { if (picked) onSelect(picked[0], picked[1]); }}>
            Применить точку
          </IonButton>
        </IonButtons>
      </IonToolbar>
    </IonFooter>
  </>;
}

export function CoordinatePickerModal({ isOpen, latitude, longitude, onDismiss, onSelect }: {
  isOpen: boolean;
  latitude: string;
  longitude: string;
  onDismiss: () => void;
  onSelect: (latitude: number, longitude: number) => void;
}) {
  const initialPoint = parseCoordinates(latitude, longitude);
  return (
    <IonModal className="coordinate-picker-modal" isOpen={isOpen} onDidDismiss={onDismiss}>
      {isOpen && <CoordinatePickerBody initialPoint={initialPoint} onCancel={onDismiss} onSelect={onSelect} />}
    </IonModal>
  );
}
