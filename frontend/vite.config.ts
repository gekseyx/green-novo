import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// В dev-режиме /api проксируется на локальный backend — CORS не задействуется.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  // .env единый для монорепо — лежит в корне, а не рядом с конфигом.
  envDir: "..",
  // MAP_START_POSITION из .env раскрывается в клиентский код — это публичное
  // значение (стартовая позиция карт), а не секрет.
  envPrefix: ["VITE_", "MAP_START_POSITION"],
  server: {
    host: true,
    port: 5173,
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
