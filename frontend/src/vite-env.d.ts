/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Стартовая позиция карт "[широта, долгота]" из корневого .env монорепо (шаблон — .env.example). */
  readonly MAP_START_POSITION?: string;
}
