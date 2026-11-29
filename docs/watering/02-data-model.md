# Модель данных — «Полив»

Проектирование моделей `backend/apps/watering/` и ER-диаграмма модуля. Общая картина платформы: [../05-data-model.md](../05-data-model.md).

## Правила (из [../03-team-workflow.md](../03-team-workflow.md))

- Базовый класс — `core.UUIDModel` (uuid PK, `created_at`/`updated_at`, встроенный архив).
- Важные данные — **архивирование** (`archived_at`, `archive()`/`restore()`), не удаление; решение о «важности» фиксируется в docstring модели.
- Ссылка на пользователя — только через `settings.AUTH_USER_MODEL`.
- Ссылка на растение — через контрактную модель `Plant` команды «Паспортизация»; импортировать её внутренности запрещено, только контрактный уровень (см. [../02-api-contracts.md](../02-api-contracts.md)).
- Изменения моделей `watering` — только этой командой; миграции коммитятся вместе с кодом.

## ER-диаграмма

```mermaid
erDiagram
    PLANT ||--o{ WATERING_SCHEDULE : "контрактная FK"
    USER ||--o{ WATERING_SCHEDULE : "владелец"
    WATERING_SCHEDULE ||--o{ WATERING_LOG : ""

    WATERING_SCHEDULE {
        uuid id PK
        uuid plant_id FK "Plant (контракт «Паспортизации»)"
        int owner_id FK "settings.AUTH_USER_MODEL"
        datetime archived_at "архив (вместо удаления)"
        datetime created_at
        datetime updated_at
    }
```

<!-- Заготовка от каркаса платформы: расписание полива и журнал выполненных поливов —
     ожидаемые сущности; состав полей, периодичность, привязка к погоде определяет команда. -->

## Реестр моделей

| Модель | Назначение | Архив? | Контрактная? |
|---|---|---|---|
| <!-- например WateringSchedule --> | расписание полива | <!-- --> | <!-- --> |

## Миграции

- Изменение модели → `python manage.py makemigrations watering` → миграция коммитится вместе с кодом.
- Миграции `watering` принадлежат только этой команде.
