// Копирует воркер maplibre-gl в public/: Vite не резолвит его динамический
// new URL внутри node_modules, поэтому путь задаётся явно через setWorkerUrl.
import { copyFileSync } from "node:fs";

copyFileSync(
  new URL("../node_modules/maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url),
  new URL("../public/maplibre-gl-worker.mjs", import.meta.url),
);
