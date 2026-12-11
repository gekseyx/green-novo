import { useEffect, useRef } from "react";
import { MapLibreMap, setWorkerUrl, type StyleSpecification } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";

// Vite не разрешает динамический new URL воркера внутри node_modules, поэтому
// путь задаём явно: копия воркера попадает в public/ через postinstall-скрипт
// (scripts/copy-maplibre-worker.mjs) и раздаётся как статика.
setWorkerUrl(`${import.meta.env.BASE_URL}maplibre-gl-worker.mjs`);

/**
 * Базовая карта OpenStreetMap (MapLibre GL JS, растровые тайлы). Каркас:
 * команды используют <MapView> внутри своих страниц, а свои источники/слои
 * добавляют через onReady(map) стандартными средствами maplibre-gl.
 */
interface MapViewProps {
  center?: [number, number];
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

export function MapView({ center = [44.723, 37.769], zoom = 13, className, onReady, onTileError }: MapViewProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const onReadyRef = useRef(onReady);
  const onTileErrorRef = useRef(onTileError);
  onReadyRef.current = onReady;
  onTileErrorRef.current = onTileError;

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const map = new MapLibreMap({
      container,
      style: makeOsmStyle(),
      center,
      zoom,
      scrollZoom: false,
    });
    // Ionic can reveal a cached page after MapLibre's initial size calculation.
    const observer = new ResizeObserver(() => map.resize());
    observer.observe(container);
    // Ошибки тайлов всплывают от источника на карту вместе с sourceId.
    map.on("error", (event) => {
      if ((event as { sourceId?: string }).sourceId === "osm") onTileErrorRef.current?.();
    });
    map.on("load", () => onReadyRef.current?.(map));
    return () => {
      observer.disconnect();
      map.remove();
    };
    // center/zoom фиксируются при создании карты, колбэки читаются через ref.
  }, []);

  return <div ref={containerRef} className={className} />;
}
