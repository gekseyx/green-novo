# Модель данных — «Паспортизация»

Проектирование моделей `backend/apps/plants/` и ER-диаграмма модуля. Общая картина платформы: [../05-data-model.md](../05-data-model.md).

## Правила (из [../03-team-workflow.md](../03-team-workflow.md))

- Базовый класс — `core.UUIDModel` (uuid PK, `created_at`/`updated_at`, встроенный архив).
- Важные данные — **архивирование** (`archived_at`, `archive()`/`restore()`), не удаление; решение о «важности» фиксируется в docstring модели.
- Ссылка на пользователя — только через `settings.AUTH_USER_MODEL`.
- `Plant` — контрактная модель: изменения только через PR с ревью команды-владельца + обновление [../02-api-contracts.md](../02-api-contracts.md) и [../05-data-model.md](../05-data-model.md).

## ER-диаграмма

```mermaid
erDiagram
    USER ||--o{ PLANT : "владелец (settings.AUTH_USER_MODEL)"
    PLANT ||--o{ PLANT_PHOTO : ""

    PLANT {
        uuid id PK
        int owner_id FK
        string name "заготовка, уточняет команда"
        string species "заготовка, уточняет команда"
        datetime archived_at "архив (вместо удаления)"
        datetime created_at
        datetime updated_at
    }
```

<!-- Заготовка от каркаса платформы: состав полей PLANT и список остальных моделей (фото паспорта, вид/сорт и т.д.) определяет команда. -->

## Реестр моделей

| Модель | Назначение | Архив? | Контрактная? |
|---|---|---|---|
| `Plant` | паспорт растения | да (важные данные) | да |

## Миграции

- Изменение модели → `python manage.py makemigrations plants` → миграция коммитится вместе с кодом.
- Миграции `plants` принадлежат только этой команде.
