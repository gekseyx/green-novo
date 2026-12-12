// Копирует воркер maplibre-gl в public/: Vite не резолвит его динамический
// new URL внутри node_modules, поэтому путь задаётся явно через setWorkerUrl.
// Имя .js (не .mjs): nginx раздаёт .mjs как application/octet-stream, и
// браузеры блокируют такой worker; воркер maplibre самодостаточен, .js ему
// подходит.
import { copyFileSync } from "node:fs";

copyFileSync(
  new URL("../node_modules/maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url),
  new URL("../public/maplibre-gl-worker.js", import.meta.url),
);
