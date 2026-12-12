import { useEffect, useRef } from "react";
import { MapLibreMap, NavigationControl, setWorkerUrl, type StyleSpecification } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";

// Vite не разрешает динамический new URL воркера внутри node_modules, поэтому
// путь задаём явно: копия воркера попадает в public/ через postinstall-скрипт
// (scripts/copy-maplibre-worker.mjs) и раздаётся как статика. Имя .js (не
// .mjs): nginx отдаёт .mjs как application/octet-stream, и браузеры блокируют
// такой worker.
setWorkerUrl(`${import.meta.env.BASE_URL}maplibre-gl-worker.js`);

// Фолбэк стартовой позиции, если MAP_START_POSITION не задан или невалиден.
const DEFAULT_START_POSITION: [number, number] = [44.723771, 37.768813];

function parseStartPosition(raw: string | undefined): [number, number] | null {
  if (!raw) return null;
  const parts = raw.replace(/[[\]\s]/g, "").split(",").map(Number);
  const [latitude, longitude] = parts;
  if (parts.length !== 2 || !Number.isFinite(latitude) || !Number.isFinite(longitude)) return null;
  if (Math.abs(latitude) > 90 || Math.abs(longitude) > 180) return null;
  return [latitude, longitude];
}

/**
 * Базовая карта OpenStreetMap (MapLibre GL JS, растровые тайлы). Каркас:
 * команды используют <MapView> внутри своих страниц, а свои источники/слои
 * добавляют через onReady(map) стандартными средствами maplibre-gl.
 */
interface MapViewProps {
  /** Фиксированный центр [широта, долгота]; без него — фолбэк из .env, затем местоположение пользователя. */
  center?: [number, number];
  /** Запрашивать местоположение после загрузки и перелетать к нему (по умолчанию true). */
  geolocate?: boolean;
  zoom?: number;
  className?: string;
  /** Вызывается один раз после загрузки стиля — можно добавлять source/layer. */
  onReady?: (map: MapLibreMap) => void;
  /** Ошибка загрузки тайлов OpenStreetMap. */
  onTileError?: () => void;
}

// Новый объект на каждую карту: MapLibre дополняет переданный style своими данными.
function makeOsmStyle(): StyleSpecification {
  return {
    version: 8,
    sources: {
      osm: {
        type: "raster",
        tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
        tileSize: 256,
        maxzoom: 19,
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      },
    },
    layers: [{ id: "osm", type: "raster", source: "osm" }],
  };
}

export function MapView({ center, geolocate = true, zoom = 13, className, onReady, onTileError }: MapViewProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const onReadyRef = useRef(onReady);
  const onTileErrorRef = useRef(onTileError);
  onReadyRef.current = onReady;
  onTileErrorRef.current = onTileError;

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    // Карта всегда открывается на стартовой позиции из .env; местоположение
    // запрашиваем после открытия и подхватываем flyTo-перелётом.
    // Env и center — [широта, долгота], MapLibre же ждёт [долгота, широта].
    const start = center ?? parseStartPosition(import.meta.env.MAP_START_POSITION) ?? DEFAULT_START_POSITION;
    const map = new MapLibreMap({
      container,
      style: makeOsmStyle(),
      center: [start[1], start[0]],
      zoom,
      scrollZoom: true,
    });
    // Кнопки "+"/"-"; pinch-жесты пальцами и зум скроллом включены в MapLibre.
    map.addControl(new NavigationControl({ showZoom: true, showCompass: false }), "top-right");
    let disposed = false;
    let userMoved = false;
    map.on("dragstart", () => { userMoved = true; });
    // Ionic can reveal a cached page after MapLibre's initial size calculation.
    const observer = new ResizeObserver(() => map.resize());
    observer.observe(container);
    // Ошибки тайлов всплывают от источника на карту вместе с sourceId.
    map.on("error", (event) => {
      if ((event as { sourceId?: string }).sourceId === "osm") onTileErrorRef.current?.();
    });
    map.on("load", () => {
      const { lat, lng } = map.getCenter();
      console.log(`широта: ${lat}`);
      console.log(`долгота: ${lng}`);
      onReadyRef.current?.(map);
      if (center || !geolocate || !("geolocation" in navigator)) return;
      navigator.geolocation.getCurrentPosition(
        (position) => {
          // Геолокация требует HTTPS; отказ/таймаут оставляют фолбэк.
          if (disposed || userMoved) return;
          map.flyTo({ center: [position.coords.longitude, position.coords.latitude], zoom });
        },
        () => { /* местоположение недоступно — остаёмся на стартовой позиции */ },
        { timeout: 10_000, maximumAge: 300_000 },
      );
    });
    return () => {
      disposed = true;
      observer.disconnect();
      map.remove();
    };
    // center/zoom фиксируются при создании карты, колбэки читаются через ref.
  }, []);

  return <div ref={containerRef} className={className} />;
}
