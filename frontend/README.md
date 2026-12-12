# frontend — единый React-SPA (mobile-first)

TypeScript + React + Vite + **Ionic Framework** (компоненты) + TailwindCSS (утилитарные стили).

Состояние: **TanStack Query** (серверное), **Zustand** (клиентское), **Dexie** (локальное IndexedDB). Карты: **OpenStreetMap + MapLibre GL JS** (`shared/components/MapView`; стартовая позиция — местоположение пользователя, иначе `MAP_START_POSITION` из корневого `.env` монорепо, шаблон — `.env.example`).

## Структура

- `src/app/` — маршруты, Ionic-табы, ProtectedRoute (владелец платформы).
- `src/shared/` — api-client с JWT, queryClient, Zustand-сторы, Dexie, общие компоненты (владелец платформы).
- `src/features/<модуль>/` — модули команд; трогайте только свою папку.

## Команды

```bash
npm install
npm run dev      # http://localhost:5173, /api проксируется на backend
npm run build    # type-check + сборка в dist/
```

## Как писать модуль (паттерн)

1. Страница = `IonPage` + `IonHeader`/`IonToolbar`/`IonContent` (см. `features/plants/pages/PlantsPage.tsx`).
2. Данные — `useQuery` с `api`-клиентом; типы — в своей feature-папке.
3. Клиентское состояние — отдельный Zustand-стор в своей feature-папке.
4. Офлайн-кэш — расширяйте схему `shared/lib/db.ts` через PR (или держите локальную Dexie-базу в своей папке).
5. Маршрут + таб подключаются в `src/app/App.tsx` (PR к владельцу платформы).

> Версии связаны: Ionic 8 требует React Router v5 (`react-router-dom` зафиксирован). Обновление React — только синхронно со всеми этими пакетами. Карты (`maplibre-gl`) от версии React не зависят.
