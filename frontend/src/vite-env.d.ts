/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Стартовая позиция карт "[широта, долгота]" из .env (см. .env.example). */
  readonly MAP_START_POSITION?: string;
}
