# Полив (команда 2)

Документация модуля «Полив». Код модуля: `backend/apps/watering/`, `frontend/src/features/watering/` (владелец — `@team-watering`, см. [CODEOWNERS](../../CODEOWNERS)).

## Индекс документации

| Файл | Содержимое |
|---|---|
| [01-scenarios.md](01-scenarios.md) | Сценарии использования |
| [02-data-model.md](02-data-model.md) | Модель данных |
| [03-ui-mockups.md](03-ui-mockups.md) | Каркасы и макеты окон |
| [04-internals.md](04-internals.md) | Внутренняя логика приложения |

## Общие документы, обязательные к соблюдению

- [../06-brandbook.md](../06-brandbook.md) — вся UI-графика модуля строится только по брендбуку; хардкод hex запрещён.
- [../02-api-contracts.md](../02-api-contracts.md) — контрактные модели и эндпоинты. Ссылки на растения — через контрактную модель `Plant` (FK), не через сетевые вызовы.
- [../03-team-workflow.md](../03-team-workflow.md) — git-flow, владение кодом, правила миграций.
- [../05-data-model.md](../05-data-model.md) — общая ER-диаграмма платформы и правило архивирования вместо удаления.

## Статус

Каркас `apps/watering` зарегистрирован; модели данных не созданы — их проектирует команда (см. [02-data-model.md](02-data-model.md)).
