# 06. Брендбук и стилизация фронтенда

Источник истины — эталонные мокапы экранов: `/home/exo/Загрузки/screen_mockups.html` (13 экранов на Ionic-компонентах + палитра в блоке `<style id="palette">`). Все команды обязаны строить UI по этому документу; расхождения с мокапом согласуются с владельцем платформы в PR.

Единственное место правки темы — `frontend/src/theme/variables.css` (создан по блоку ниже и подключён в `main.tsx` до `index.css`). Хардкод цветов в компонентах запрещён.

## 1. Бренд

| Элемент | Значение |
|---|---|
| Название | **Укоренись в Новороссийске** (рус.-яз. название платформы; в коде и репозитории — Green Novo) |
| Характер | спокойный, «живой», ботанический; зелёный акцент, много воздуха, скруглённые формы |
| Знак (логомарка) | официальный логотип `docs/logo.png` (дерево-якорь): круглая форма на белой подложке, исходник для генерации — `frontend/public/logo-circle.png` (256 px), `favicon.png` (64 px), `apple-touch-icon.png` (180 px). На экранах — 64×64 (`BrandMark`). Leaf-квадрат из мокапов — плейсхолдер, заменён логотипом |
| Использование знака | страница входа — **полноразмерный логотип 440×440** над названием, по центру; форма регистрации ученика — круглая версия 64×64; тулбары разделов — круглая версия 26 px слева от заголовка (`SectionTitle`); фавиконка/ярлык — `favicon.png`/`apple-touch-icon.png`. В остальных местах не дублируется |
| Подпись к знаку | название 24 px / 700; вспомогательный текст 14 px цветом muted |
| Иконка аватара ассистента | круглый 30 px, фон `primary`, `sparklesOutline` белым |

## 2. Палитра

Семь смысловых цветов + три нейтральных. Роль каждого зафиксирована — перекличка между разделами запрещена:

| Токен | HEX | Роль в продукте |
|---|---|---|
| `primary` | `#2e8060` | акцент приложения: тулбары, основные кнопки, выбранные вкладки, FAB, «сегодня», полив по плану |
| `secondary` | `#2673b3` | вода: дождь и всё, что связано с поливом извне (осадки, «Следующий полив») |
| `tertiary` | `#7157d6` | наблюдения и заметки: статусы «Цветение», график роста |
| `success` | `#2b8339` | выполнено, растение в норме: «Рост», отмеченные дни полива, прогресс |
| `warning` | `#e8930c` | срочно, скоро срок: «Нужен полив», «Срочно», «В работе». Текст поверх — **чёрный** (у остальных цветов — белый) |
| `danger` | `#cf3b3b` | ошибка, вмешательство: «Требует внимания», «Просрочено», активный пин на карте |
| `light` | `#f4f6f3` | светлые подложки |
| `medium` | `#7f8b85` | второстепенное: статусы «Прорастает»/«Покой», clear-кнопки, иконки в строках |
| `dark` | `#26332c` | тёмный текст/элементы; визуально совпадает с тональностью «хвойный» |

### CSS-переменные (вставить в `frontend/src/theme/variables.css`)

У каждого цвета Ionic ждёт **все шесть** свойств: `-rgb`, `-contrast`, `-contrast-rgb`, `-shade` (базовый + 12% чёрного — «нажато»), `-tint` (базовый + 10% белого — «наведено»). Производные для нового цвета считает только [генератор Ionic](https://ionicframework.com/docs/theming/color-generator), руками не подбирать.

```css
:root {
  --ion-color-primary: #2e8060;
  --ion-color-primary-rgb: 46, 128, 96;
  --ion-color-primary-contrast: #ffffff;
  --ion-color-primary-contrast-rgb: 255, 255, 255;
  --ion-color-primary-shade: #287154;
  --ion-color-primary-tint: #438d70;

  --ion-color-secondary: #2673b3;
  --ion-color-secondary-rgb: 38, 115, 179;
  --ion-color-secondary-contrast: #ffffff;
  --ion-color-secondary-contrast-rgb: 255, 255, 255;
  --ion-color-secondary-shade: #21659e;
  --ion-color-secondary-tint: #3c81bb;

  --ion-color-tertiary: #7157d6;
  --ion-color-tertiary-rgb: 113, 87, 214;
  --ion-color-tertiary-contrast: #ffffff;
  --ion-color-tertiary-contrast-rgb: 255, 255, 255;
  --ion-color-tertiary-shade: #634dbc;
  --ion-color-tertiary-tint: #7f68da;

  --ion-color-success: #2b8339;
  --ion-color-success-rgb: 43, 131, 57;
  --ion-color-success-contrast: #ffffff;
  --ion-color-success-contrast-rgb: 255, 255, 255;
  --ion-color-success-shade: #267332;
  --ion-color-success-tint: #408f4d;

  --ion-color-warning: #e8930c;
  --ion-color-warning-rgb: 232, 147, 12;
  --ion-color-warning-contrast: #000000;
  --ion-color-warning-contrast-rgb: 0, 0, 0;
  --ion-color-warning-shade: #cc810b;
  --ion-color-warning-tint: #ea9e24;

  --ion-color-danger: #cf3b3b;
  --ion-color-danger-rgb: 207, 59, 59;
  --ion-color-danger-contrast: #ffffff;
  --ion-color-danger-contrast-rgb: 255, 255, 255;
  --ion-color-danger-shade: #b63434;
  --ion-color-danger-tint: #d44f4f;

  --ion-color-light: #f4f6f3;
  --ion-color-light-rgb: 244, 246, 243;
  --ion-color-light-contrast: #000000;
  --ion-color-light-contrast-rgb: 0, 0, 0;
  --ion-color-light-shade: #d7d8d6;
  --ion-color-light-tint: #f5f7f4;

  --ion-color-medium: #7f8b85;
  --ion-color-medium-rgb: 127, 139, 133;
  --ion-color-medium-contrast: #000000;
  --ion-color-medium-contrast-rgb: 0, 0, 0;
  --ion-color-medium-shade: #707a75;
  --ion-color-medium-tint: #8c9791;

  --ion-color-dark: #26332c;
  --ion-color-dark-rgb: 38, 51, 44;
  --ion-color-dark-contrast: #ffffff;
  --ion-color-dark-contrast-rgb: 255, 255, 255;
  --ion-color-dark-shade: #212d27;
  --ion-color-dark-tint: #3c4741;
}
```

Фон и текст (`--ion-background-color`, `--ion-text-color`) остаются стандартными для Ionic. Если когда-нибудь понадобится их менять — обязательный пересчёт ступеней `--ion-text-color-step-*` и `--ion-background-color-step-*`, от них наследуют оттенки многие компоненты.

## 3. Статусная модель (канонический маппинг цвет ↔ смысл)

Статусы растения (`STATUS_COLOR`, обязателен для бейджей и чипов во всех модулях):

| Статус | Цвет |
|---|---|
| Прорастает | `medium` |
| Рост | `success` |
| Цветение | `tertiary` |
| Плодоносит | `primary` |
| Покой | `medium` |
| Нужен полив | `warning` |
| Требует внимания | `danger` |

Прочие канонические метки: «Срочно» / «В работе» — `warning`, «Выполнено» — `success`, «Дождь» — `secondary`, «Сегодня» — `tertiary`, «Просрочено» — `danger`. Заводить новый статус без цвета из палитры нельзя.

## 4. Типографика

- Шрифт — системный стек Ionic (`-apple-system, Segoe UI, Roboto, …`), свой шрифт не подключать.
- Заголовки страниц (`IonTitle`): 17 px / 600 (делает сам Ionic); название бренда — 24 px / 700.
- Заголовки списков/секций (`h2` в `IonLabel`): 15–16 px / 600.
- Вторичный текст: 13–14 px, цвет muted (`--ion-color-step-700` / `--page-muted`).
- Даты и числа в календарях/лентах: `font-variant-numeric: tabular-nums`.
- Подсказки-примечания (`IonNote.hint`): 13 px, по центру, с боковыми отступами 32 px. Базовое правило рассчитано на заметку под полем ввода (отрицательный отступ сверху подтягивает её к полю); под блоковой кнопкой используйте модификатор `hint--button` (зазор 16 px сверху).

## 5. Иконки

- Набор — **Ionicons**, стиль **outline** по умолчанию (заполненный `leaf` допустим только в hero-заголовках карточек).
- Канонические иконки разделов таб-бара: Паспорт — `leafOutline`, Полив — лейка (кастомный SVG, см. ниже), Наблюдение — `eyeOutline`, Ассистент — `chatbubbleEllipsesOutline`.
- Часто используемые: `addOutline`, `cameraOutline`, `calendarClearOutline`, `locationOutline`, `personOutline`, `schoolOutline`, `sparklesOutline`, `resizeOutline`, `textOutline`, `checkmarkOutline`, `rainyOutline`, `waterOutline`, `micOutline`, `arrowUp`, `menuOutline`, `createOutline`, `copyOutline`, `refreshOutline`, `thumbsUpOutline`, `thumbsDownOutline`, `ellipsisHorizontal`.
- Иконки в строках списков — `color="medium"`, размер задаёт Ionic.
- Кастомная иконка допустима **только если её нет в Ionicons** (как лейка). Правила рисования: viewBox `0 0 512 512`, `stroke="currentColor"`, `stroke-width="32"`, `stroke-linecap/linejoin="round"`, `fill="none"` — строго в стиле Ionicons. Лейка (эталон):

```
M184 280a40 40 0 0 1 40-40h176a40 40 0 0 1 40 40v128a40 40 0 0 1-40 40H224a40 40 0 0 1-40-40Z
M248 240v-24a64 64 0 0 1 128 0v24
M184 336 110 205
M64 236l92-60
M80 201 62 174
M99 188 82 161
M119 175 102 148
```

## 6. Графические элементы

### 6.1 Фото-плейсхолдеры растений

Пока нет реальных фото, превью рисуются градиентом-парой по «тону» растения: диагональ `135deg`, светлый тон → насыщенный, в центре иконка `leafOutline`/`sunnyOutline`, цвет иконки — тёмно-зелёный с прозрачностью 0.48 (`rgba(22, 61, 40, 0.48)`). Токены (классы `photo--<tone>`):

| Тон | Градиент (135°) |
|---|---|
| `oak` | `#d9e9cf → #86b98c` |
| `bean` | `#e6efc9 → #a2c266` |
| `cress` | `#e2f0c6 → #9fcf6d` |
| `sun` | `#f7edc6 → #e7bf52` |
| `mint` | `#d4eee4 → #7cc2ab` |
| `tomato` | `#f6d9cf → #e0806e` |
| `pea` | `#e0eec4 → #93bd62` |

Размеры: миниатюра в списке 56×56 (радиус 12), малая 44×44, hero на карточке — высота 150 px (иконка 64 px), плитка в форме — 84×84 (радиус 12).

### 6.2 Карта участка

- Подложка `#eef2e6`; дорожки `#faf7ef` (stroke 14, скруглённые); школа `#e6e2d7` / контур `#cbc6b8`; теплица `#cfe8d3` / `#93c79e`; грядки `#cfe2b8` / `#9dbd82`; клумба `#f1dcc4` / `#dcbf99`; деревья `#b7d4ad`. Подписи объектов — 12 px / 600, цвет темнее заливки (`#7a7466`, `#3d7a4c`, `#5b7a3a`, `#8a6a3f`).
- Пины — `locationOutline` цветом смысловой зоны (`primary` участок, `secondary` теплица, `tertiary` кабинет); активный пин — `danger` и крупнее (44 px против 32 px); тень `drop-shadow(0 2px 2px rgba(0,0,0,0.3))`; подпись — белая пилюля (радиус 999, 11 px / 600, тень `0 1px 4px rgba(0,0,0,0.2)`).
- Легенда — белая карточка (прозрачность 0.92, радиус 10, тень `0 2px 8px rgba(0,0,0,0.14)`), точки-маркеры 10 px цветов `primary/secondary/tertiary`.
- Выбранное растение — карточка `IonCard` снизу экрана: статус-чип + кнопка «Открыть паспорт».

### 6.3 График роста (наблюдения)

- Линия и точки — `tertiary` (stroke 2.5, точки — белая заливка с обводкой `tertiary`); область под линией — `rgba(113, 87, 214, 0.14)` (т.е. `rgba(var(--ion-color-tertiary-rgb), 0.14)`); сетка — `--ion-color-step-200`, толщина 1. Заголовок: «Высота за 4 недели» + текущее значение 18 px / 700 цветом `tertiary`. Подписи оси — 12 px muted.

### 6.4 Лента дней (−5 … +5, карточка растения и календарь полива)

- Контейнер: белая карточка, радиус 16, тень `0 2px 10px rgba(0,0,0,0.05)`, заголовок 14 px / 600 + muted-подпись диапазона.
- Состояния дня: прошедший — номер серым; будущий — номер `primary` с обводкой `rgba(var(--ion-color-primary-rgb), 0.55)` 1.5 px; **сегодня** — залит `primary`, текст `primary-contrast`; полив по плану — фон `rgba(var(--ion-color-primary-rgb), 0.12)` + иконка лейки `primary`; дождь — фон `rgba(var(--ion-color-secondary-rgb), 0.12)` + `rainyOutline` `secondary`.
- В календаре `IonDatetime` (highlightedDates) те же смыслы: план — `primary`, выполнено — `success`, дождь — `secondary`.
- Номер дня — круг 24 px, 12.5 px / 600, `tabular-nums`; день недели над ним 10 px.

### 6.5 Чат ассистента (стиль DeepSeek)

- Фон ленты — `--ion-color-step-50`; разделитель «Сегодня» — 12 px, серый, по центру.
- Сообщение пользователя: пузырь справа, макс. ширина 84%, фон `--ion-color-step-200`, радиусы `18px 18px 4px 18px`.
- Ответ бота: сетка «аватар 30 px + текст», аватар — круг `primary` c `sparklesOutline`; текст 15 px, line-height 1.6; списки и жирные акценты внутри допустимы.
- Действия под ответом (копировать / перегенерировать / 👍 / 👎) — `IonButton fill="clear" size="small"`, цвет серый.
- Композер (`IonFooter`): белая капсула с рамкой `--ion-color-step-250`, радиус 22, тень `0 2px 10px rgba(0,0,0,0.06)`; слева `micOutline` и пилюли-режимы (28 px, 12 px текст; активная — `primary` на фоне `rgba(var(--ion-color-primary-rgb), 0.12)`); справа круглая кнопка отправки 34 px (`arrowUp`).

### 6.6 Прочие элементы

- **Зона добавления фото** (drop-зона): 132 px, рамка 2 px dashed `--ion-color-step-350`, радиус 16, фон `--ion-color-step-50`, иконка камеры 32 px цветом `primary`, подпись 15 px / 600 + small 12 px muted. Кнопка «+ фото» в форме — 84×84, dashed, иконка `primary`; hover — рамка `primary`, фон `rgba(var(--ion-color-primary-rgb), 0.06)`.
- **Аватары-инициалы** (исполнители задания): круг/квадрат `IonAvatar` 30–40 px, фон `--ion-color-primary-tint`, текст `primary-contrast` 12 px / 700.
- **Отмеченные как выполненные строки**: текст заголовка зачёркнут, цвет `--ion-color-step-450`.
- **Прогресс**: `IonProgressBar` (в списке дня — `primary`, в карточке задания — `success`) + подпись «Выполнено N из M» 13 px.

## 7. Компонентные паттерны

- Стиль компонентов — **Material (`mode="md"`)** по умолчанию, зафиксирован в `setupIonicReact({ mode: "md" })` (`App.tsx`); переключение на iOS — только средствами Ionic, отдельных стилей не писать.
- Tailwind подключается **без preflight** (`@import "tailwindcss/theme.css"` + `utilities.css` в `index.css`): базовые стили даёт Ionic (normalize/structure), preflight Tailwind поверх них ломает раскладку.
- Основная область — колонка не шире **920 px** по центру окна: на широких экранах контент и заголовки не растягиваются на весь экран (правило в `index.css`: `ion-toolbar::part(container)`, `ion-content::part(scroll)`); фон тулбара и контента остаётся во всю ширину.
- Экраны собраны из Ionic-компонентов без перекройства: `IonHeader/IonToolbar` (+ `IonSearchbar` вторым тулбаром), `IonList`/`IonItem` (списки `inset` — на формах и карточках), `IonChip` — выбор статуса/фильтров, `IonBadge` — статусы в строках, `IonFab` (bottom-end, `primary`) — создание сущности, `IonSegment` — переключатели (роль при входе, фильтры наблюдений), `IonNote` — пояснения.
- Тулбары разделов — `color="primary"` (белый текст); экраны входа и ассистента — тулбар по умолчанию (светлый).
- Основное действие формы — одна блоковая `IonButton expand="block"` внизу; вторичные действия — `fill="outline" color="medium"` или `fill="clear" color="medium"`. Ссылочные переходы («Войти», «Зарегистрироваться») — обычные ссылки под кнопкой, hover — `primary-shade`.
- Поля: `labelPlacement="stacked"`, у полей входа — автозаполнение (`autocomplete`) и `IonInputPasswordToggle color="medium"`. Иконка-префикс в полях даты/числа — `color="medium"`.
- Кастомные блоки (карта, лента дней, график, чат) оформляются своим CSS в стиле мокапа; имена классов — БЭМ (`strip__title`, `msg--bot`, `photo--oak`).
- Радиусы: миниатюры/плитки 12 px, карточки-секции и drop-зоны 16 px, композер и логомарка 22 px, пилюли/круги 999 px.
- Тени: карточки-секции `0 2px 10px rgba(0, 0, 0, 0.05)`, композер `0 2px 10px rgba(0, 0, 0, 0.06)`, всплывающие (легенда, подпись пина) `0 2px 8px rgba(0, 0, 0, 0.14)` … `0 1px 4px rgba(0, 0, 0, 0.2)`.
- Полупрозрачные состояния считать от `-rgb` переменных: `rgba(var(--ion-color-primary-rgb), 0.12)` — не подбирать hex вручную.
- Безопасные зоны: нижние футеры учитывают `env(safe-area-inset-bottom)`.

## 8. Чек-лист команды перед PR

1. Цвета берутся только из `--ion-color-*`; новых hex в компонентах нет (кроме палитры карты/градиентов из п. 6).
2. Статусы растения окрашены строго по таблице п. 3.
3. Иконки — Ionicons outline; кастомные SVG соответствуют правилам п. 5.
4. Все шесть свойств цвета присутствуют в `variables.css`; производные — из генератора.
5. Кнопки: одна блоковая primary-кнопка на экран/форму, вторичные — outline/clear.
6. Радиусы, тени и прозрачности соответствуют п. 6–7; превью без реального фото использует градиентные токены.
7. Экран в режиме `md` выглядит как в мокапе (сверка с соответствующим экраном `screen_mockups.html`).
