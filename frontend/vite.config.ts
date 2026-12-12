import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";
import { VitePWA } from "vite-plugin-pwa"; // <-- Подключаем плагин

// В dev-режиме /api проксируется на локальный backend — CORS не задействуется.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const backendTarget = env.VITE_API_URL || "http://localhost:8000";

  return {
    plugins: [
      react(), 
      tailwindcss(),
      // <-- Настраиваем PWA через плагин
      VitePWA({
        registerType: 'autoUpdate',
        includeAssets: ['favicon.png', 'apple-touch-icon.png'], // Файлы из папки public
        manifest: {
          short_name: "Дневник",
          name: "Дневник наблюдений",
          icons: [
            {
              src: "/logo-circle.png",
              sizes: "192x192",
              type: "image/png"
            },
            {
              src: "/logo.png",
              sizes: "512x512",
              type: "image/png"
            }
          ],
          theme_color: "#2e8060",
          background_color: "#ffffff",
          display: "standalone"
        },
        // main-чанк с maplibre-gl (~2.7 МБ) больше дефолтного лимита precache 2 MiB.
        workbox: {
          maximumFileSizeToCacheInBytes: 3 * 1024 * 1024,
        }
      })
    ],
    envDir: "..",
    envPrefix: ["VITE_", "MAP_START_POSITION"],
    server: {
      host: true,
      port: 5173,
      proxy: {
        "/api": {
          target: backendTarget,
          changeOrigin: true,
        },
        "/media": {
          target: backendTarget,
          changeOrigin: true,
        },
      },
    },
  };
});