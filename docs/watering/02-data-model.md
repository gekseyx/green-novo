# Модель данных — Полив

Проектирование моделей backend/apps/watering/ и ER-диаграмма модуля.

## Правила

- Базовый класс — каркас core: `created_at`/`updated_at`, встроенный архив. **PK и FK — `int`** (BigAutoField; решение владельца от 06.12.2026): нужна базовая модель каркаса с int PK вместо `core.UUIDModel` (uuid) — задача на core.
- Важные данные — архивирование (archived_at, archive()/restore()), не удаление.
- Ссылка на пользователя — только через settings.AUTH_USER_MODEL.
- Ссылка на растение — через контрактную модель Plant команды Паспортизация (внешняя сущность).
- Изменения моделей watering — только этой командой; миграции коммитятся вместе с кодом.

## Внешние сущности

| Внешняя сущность | Модель платформы | Назначение |
|---|---|---|
| `PLANT` | `plants.Plant` — контракт «Паспортизации» (модель в коде не создана) | Карточка растения; ожидаемые контрактные поля — `soil_type`, `soil_moisture_target_percent`, `широта`/`долгота` (погодная адаптация) |
| `ВИД_РАСТЕНИЯ` | справочник «Паспортизации» (контракт) | Норма полива вида: `интервал_полива_дней`, `время_полива` — источник расписания по SC-09 |
| `USER` | `User` (accounts, реализовано) | Учётные записи платформы; `owner_id` и `watered_by_id` — FK на него |

В диаграмме внешние сущности показаны без полей; ссылаться на поля `Plant` запрещено — только API-контракт.

## ER-диаграмма

```mermaid
erDiagram
    PLANT ||--o{ WATERING_SCHEDULE : plant_id
    USER ||--o{ WATERING_SCHEDULE : owner_id
    WATERING_SCHEDULE ||--o{ WATERING_LOG : schedule_id
    USER ||--o{ WATERING_LOG : watered_by_id
    WATERING_SCHEDULE ||--o{ WATERING_SCHEDULE_ADJUSTMENT : schedule_id

    WATERING_SCHEDULE {
        int id PK
        int plant_id FK
        int norm_source_id FK
        int owner_id FK
        int interval_days
        time preferred_watering_time
        text notes
        datetime last_watered_at
        date next_watering_date
        bool weather_adjustment_enabled
        datetime archived_at
        string sync_status
        datetime created_at
        datetime updated_at
    }

    WATERING_LOG {
        int id PK
        int schedule_id FK
        int watered_by_id FK
        datetime watered_at
        float water_amount_liters
        text notes
        string status
        date scheduled_next_date
        datetime archived_at
        string sync_status
        datetime created_at
        datetime updated_at
    }

    WATERING_SCHEDULE_ADJUSTMENT {
        int id PK
        int schedule_id FK
        string reason
        int adjustment_days
        datetime applied_at
        datetime reverted_at
        datetime archived_at
        datetime created_at
        datetime updated_at
    }
```

## Реестр моделей

| Модель | Назначение | Архив? | Контрактная? |
|---|---|---|---|
| WateringSchedule | расписание полива | да (наследует базовый класс каркаса) | нет |
| WateringLog | запись о выполненном поливе | да (наследует базовый класс каркаса) | нет |
| WateringScheduleAdjustment | история адаптаций к погоде | да (наследует базовый класс каркаса) | нет |

## Поля WateringSchedule

- **id** (int, PK, автоинкремент): уникальный идентификатор расписания (из базового класса каркаса)
- **plant_id** (int, FK): ссылка на контрактную модель `Plant` (обязательно)
- **norm_source_id** (int, FK, optional): норма вида (`ВИД_РАСТЕНИЯ`, контракт «Паспортизации»), из которой взят интервал при создании по SC-09; NULL — интервал задан вручную
- **owner_id** (FK to `settings.AUTH_USER_MODEL`): пользователь, создавший расписание (teacher или student)
- **interval_days** (PositiveInteger): дни между поливами (по умолчанию 3)
- **preferred_watering_time** (Time, optional): рекомендуемое время полива (для напоминаний)
- **notes** (TextField): заметки по поливу
- **last_watered_at** (DateTime, optional): дата-время последнего полива — **денормализованный кэш**, синхронизируется через Django Signal при изменении WateringLog (см. 04-internals.md)
- **next_watering_date** (Date): дата следующего полива — **денормализованное поле, хранится для индексации и сортировки**, пересчитывается при: создании расписания, логировании полива, редактировании interval_days, адаптации к погоде (см. алгоритм ниже)
- **weather_adjustment_enabled** (Boolean, default=False): включена ли автоадаптация к погоде
- **sync_status** (CharField, default='synced'): статус синхронизации с сервером (`pending`, `synced`, `error`) для оффлайн-режима
- **archived_at** (DateTime, optional): дата архивирования (soft-delete, из базового класса каркаса)
- **created_at**, **updated_at**: метки времени (из базового класса каркаса)

**Примечание:** поля `soil_type` и `soil_moisture_target_percent` находятся на контрактной модели `Plant` (команда 1). При редактировании расписания эти данные отображаются из `Plant` как read-only справочная информация через API.

## Поля WateringLog

- **id** (int, PK, автоинкремент): уникальный идентификатор лога (из базового класса каркаса)
- **schedule_id** (int, FK): обязательная ссылка на расписание; полив растения без расписания сначала создаёт расписание по норме из справочника (SC-09)
- **watered_by_id** (FK to `settings.AUTH_USER_MODEL`): кто отметил полив (teacher или student)
- **watered_at** (DateTime): когда был полив
- **water_amount_liters** (Float, optional): количество воды в литрах (если датчик есть)
- **notes** (TextField): заметки о конкретном поливе
- **status** (CharField): `normal | overdue | recovered` — вычисляется в момент создания лога на основе schedule.next_watering_date и истории (см. алгоритм в 04-internals.md); первый полив при автоматическом создании расписания получает `normal`
- **scheduled_next_date** (Date, optional): **snapshot** значения schedule.next_watering_date на момент создания лога — необходимо для точного вычисления status, даже если расписание впоследствии отредактировано
- **sync_status** (CharField, default='synced'): статус синхронизации с сервером для оффлайн-режима
- **archived_at** (DateTime, optional) (из базового класса каркаса)
- **created_at**, **updated_at**: метки времени (из базового класса каркаса)

## Поля WateringScheduleAdjustment

- **id** (int, PK, автоинкремент) (из базового класса каркаса)
- **schedule_id** (int, FK): ссылка на расписание
- **reason** (CharField): `rain_forecast | high_humidity | heat_wave | manual_override`
- **adjustment_days** (Integer): на сколько дней сдвинули next_watering_date (может быть отрицательное для ускорения)
- **applied_at** (DateTime): когда применили адаптацию
- **reverted_at** (DateTime, optional): когда отменили адаптацию (если её позже отменили)
- **archived_at** (DateTime, optional) (из базового класса каркаса)
- **created_at**, **updated_at**: дата создания и обновления записи (из базового класса каркаса)

**Примечание:** поле `adjusted_interval_days` удалено. Эффективный интервал вычисляется как `interval_days + adjustment_days`. Это упрощает логику и избегает дублирования.

## Вычисляемые статусы расписания (не хранятся в БД)

Определяются на фронте/бэке по next_watering_date и last_watered_at:

- **in_schedule**: следующий полив ещё не наступил, осталось > 1 дня
- **watering_today**: next_watering_date == сегодня
- **overdue**: next_watering_date < сегодня (растение не полито в срок)
- **just_watered**: last_watered_at был < 2 часов назад

## Логика расчётов

### Дата следующего полива (next_watering_date)

Пересчитывается в следующих случаях (см. детальную реализацию в 04-internals.md):

1. **При создании расписания**: `next_watering_date = сегодня + interval_days`; если оно создаётся после отметки полива по SC-09, расчёт ведётся от даты фактического полива
2. **После логирования полива**: `next_watering_date = log.watered_at + schedule.interval_days`
3. **При редактировании interval_days**: `next_watering_date = max(сегодня, last_watered_at) + новый_interval_days`
4. **При адаптации к погоде**: `next_watering_date = сегодня + (interval_days + adjustment_days)`
5. **При ручной корректировке**: `next_watering_date` устанавливается явно

### Первый полив растения без расписания (SC-09)

1. Получить норму вида из контракта «Паспортизации» (`ВИД_РАСТЕНИЯ`: `интервал_полива_дней`, `время_полива`) и создать активное расписание с её интервалом и другими доступными параметрами, заполнив `norm_source_id`. Время напоминания остаётся необязательным, если оно не задано в норме.
2. Создать `WateringLog` с обязательной ссылкой на это расписание и фактическим временем полива. Для первого полива `status = normal`, а `scheduled_next_date` не задана, поскольку ранее запланированной даты не было.
3. Установить `last_watered_at` по записи и `next_watering_date` на дату полива плюс базовый интервал. Пользователь может затем отредактировать расписание.

Создание расписания и записи полива должно быть атомарным: при ошибке ни одна из них не сохраняется. Повторная или одновременная операция не должна создавать второе активное расписание. В оффлайн-режиме нужны локально доступная норма и сохранение связи между записями; способ разрешения конфликтов синхронизации требует отдельного определения.

### Адаптация к погоде

Фоновая задача (Celery) ежедневно для расписаний с weather_adjustment_enabled=true:

1. Проверить прогноз погоды для локации растения
2. Определить тип адаптации:
   - **rain_forecast**: дождь прогнозируется на 3+ дня → adjustment_days = +1 или +2 (отсрочить полив)
   - **high_humidity**: влажность воздуха >70% → adjustment_days = +1
   - **heat_wave**: жара и сухо → adjustment_days = -1 (ускорить полив)
   - **manual_override**: учитель вручную переопределил адаптацию
3. Создать запись WateringScheduleAdjustment с соответствующими значениями
4. Пересчитать next_watering_date = сегодня + (interval_days + adjustment_days)

### Синхронизация last_watered_at через Django Signal

При создании или удалении WateringLog:
- Signal `post_save`: обновить schedule.last_watered_at = нового_лога.watered_at
- Signal `post_delete`: найти предыдущий лог для этого расписания, если есть — использовать его watered_at, иначе очистить last_watered_at

## Контрактные ограничения

- **Plant FK обязателен** (не может быть null)
- **Мягкое удаление (архивация)**: Так как важные данные не удаляются, архивация `Plant` (archived_at != null) должна каскадно переводить связанные расписания в архив или блокировать их редактирование, но **не удалять** их физически из БД. Физическое удаление (DELETE) запрещено на уровне БД (использовать `on_delete=models.PROTECT`).
- **Ссылаться на поля Plant запрещено**; использовать только API контракт (plant_id и данные, полученные через endpoint)
- **soil_type и soil_moisture_target_percent** должны быть на Plant (контракт команды 1; согласовано владельцем 07.12.2026)
- **Норма полива вида** (`интервал_полива_дней`, `время_полива`) — на `ВИД_РАСТЕНИЯ` (контракт команды 1; согласовано 07.12.2026)
- **Факт полива — только `WateringLog`**: дневник читает логи по API (`GET /api/v1/watering/logs/?plant=<id>`), своих записей полива не создаёт (решение по моделям diary от 07.12.2026)
- **Одно активное расписание на растение** (валидация при создании)
- **Архивированное расписание** (archived_at != null) не может быть отредактировано, но его логи сохраняются
- **Изменения моделей watering** — только этой командой; миграции коммитятся вместе с кодом.
