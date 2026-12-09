import { useEffect, type ReactNode } from "react";
import { MapContainer, TileLayer, useMap } from "react-leaflet";
import "leaflet/dist/leaflet.css";

/**
 * Базовая карта OpenStreetMap (Leaflet). Каркас: команды используют
 * <MapView> внутри своих страниц, добавляя маркеры/слои по необходимости.
 */
interface MapViewProps {
  center?: [number, number];
  zoom?: number;
  className?: string;
  children?: ReactNode;
  onTileError?: () => void;
}

function MapResize() {
  const map = useMap();
  useEffect(() => {
    // Ionic can reveal a cached page after Leaflet's initial size calculation.
    const observer = new ResizeObserver(() => map.invalidateSize());
    observer.observe(map.getContainer());
    return () => observer.disconnect();
  }, [map]);
  return null;
}

export function MapView({ center = [44.723, 37.769], zoom = 13, className, children, onTileError }: MapViewProps) {
  return (
    <MapContainer center={center} zoom={zoom} scrollWheelZoom={false} className={className}>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        eventHandlers={{ tileerror: () => onTileError?.() }}
      />
      <MapResize />
      {children}
    </MapContainer>
  );
}
