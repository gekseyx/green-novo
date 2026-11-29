import { MapContainer, TileLayer } from "react-leaflet";
import "leaflet/dist/leaflet.css";

/**
 * Базовая карта OpenStreetMap (Leaflet). Каркас: команды используют
 * <MapView> внутри своих страниц, добавляя маркеры/слои по необходимости.
 */
interface MapViewProps {
  center?: [number, number];
  zoom?: number;
  className?: string;
}

export function MapView({ center = [55.7558, 37.6173], zoom = 10, className }: MapViewProps) {
  return (
    <MapContainer center={center} zoom={zoom} scrollWheelZoom={false} className={className}>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
    </MapContainer>
  );
}
