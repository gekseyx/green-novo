# 05. Модель данных (ER-диаграмма)

Модель данных блока «Авторизация и пользователи» (`backend/apps/accounts`). Модель `Plant` сейчас **не создаётся** — она относится к приложению «Паспортизация» (команда 1) и будет добавлена там; каркас `apps/plants` уже зарегистрирован. Диаграмма — Mermaid, рендерится нативно на GitHub/GitLab.

## ER-диаграмма

```mermaid
erDiagram
    USER ||--o| TEACHER_PROFILE : "роль teacher"
    USER ||--o| STUDENT_PROFILE : "роль student"
    USER |o--o{ SCHOOL_CLASS : "ответственный учитель класса"
    USER }o--o| USER : "approved_by (модерация)"
    TEACHER_PROFILE }o--|| SCHOOL : "работает в"
    SCHOOL ||--o| TEACHER_PROFILE : "ответственный учитель школы"
    SCHOOL ||--o{ SCHOOL_CLASS : ""
    SCHOOL_CLASS ||--o{ STUDENT_PROFILE : ""
    STUDENT_PROFILE }o--|| SCHOOL : "денормализация школы"

    USER {
        int id PK
        string username UK "A0000 | T0000 | S0000 (генерируется)"
        string password
        string first_name
        string last_name
        enum role "admin | teacher | student"
        email email "NULL у школьников"
        datetime email_verified_at "NULL = email не подтверждён"
        datetime approved_at "NULL = не подтверждён админом"
        int approved_by_id FK "администратор, подтвердивший"
        bool is_active
        datetime date_joined
    }

    SCHOOL {
        uuid id PK
        string name UK
        int responsible_teacher_id FK "1-1 к TeacherProfile этой школы, NULL допустим"
        datetime created_at
        datetime updated_at
    }

    TEACHER_PROFILE {
        uuid id PK
        int user_id FK "OneToOne"
        uuid school_id FK "одна школа на учителя"
        datetime created_at
        datetime updated_at
    }

    SCHOOL_CLASS {
        uuid id PK
        uuid school_id FK
        int teacher_id FK "ответственный за класс, NULL допустим"
        string name "например 7А"
        datetime created_at
        datetime updated_at
    }

    STUDENT_PROFILE {
        uuid id PK
        int user_id FK "OneToOne"
        uuid school_id FK "денормализовано из класса"
        uuid school_class_id FK "привязка при создании"
        datetime created_at
        datetime updated_at
    }
```

## Сущности

| Сущность | Назначение | Ключевые правила |
|---|---|---|
| **User** | Учётная запись с ролью `admin` / `teacher` / `student` | `username` **всегда генерируется** по схеме «буква категории + 4 цифры»: `A0000` (администратор), `T0000` (учитель), `S0000` (школьник). Вход — **по username или по email**. Email хранится у учителей и админов, у школьников `NULL`. |
| **School** | Школа. Ведётся администратором (он координирует все школы) | Название уникально. **Ответственный учитель задаётся в карточке школы** отдельной связью **1-1 на `TeacherProfile`** (`responsible_teacher`), а не флагом в профиле. |
| **TeacherProfile** | Профиль учителя: одна школа, отвечает за классы | Несколько учителей работают в одной школе и отвечают за классы; кто из них ответственный за школу — определяет карточка школы. 1-1 гарантирует: профиль может быть ответственным максимум за одну школу. |
| **SchoolClass** | Класс в школе (например «7А») | Уникальность имени в рамках школы. За классом закреплён учитель (у учителя — несколько классов). UUID класса — ключ QR-ссылки регистрации учеников (unguessable). |
| **StudentProfile** | Профиль школьника | Создаётся по QR-ссылке класса, **привязан к классу сразу**, модерации не требует. Идентификатор входа — `username` вида `S0000`, уникален глобально → вход «код + пароль» без выбора школы. Персональных данных нет: соответствие «код → ученик» учитель ведёт вне платформы. |

## Ограничения целостности (constraints)

| Имя | Смысл |
|---|---|
| `username_category_code_format` | CheckConstraint: `username` соответствует `^[ATS][0-9]{4}$` |
| `User.username UNIQUE` | Код учётной записи уникален глобально |
| `User.email UNIQUE` | Email уникален; у школьников `NULL` (NULL не конфликтуют) |
| `uniq_class_name_per_school` | Имена классов уникальны в рамках школы |

Кросс-табличные правила (проверяются на уровне `clean()`/API, не БД):
- ответственный учитель школы (`School.responsible_teacher`) должен работать в этой школе;
- учитель, закреплённый за классом, должен работать в школе этого класса;
- школа `StudentProfile` должна совпадать со школой его класса.

## Генерация username

`User.generate_username(role)` — следующий свободный код категории: `A0001, A0002, ...`, `T0001, ...`, `S0001, ...`. Номера **не переиспользуются** (max+1), чтобы освобождённые коды не доставались новым пользователям (учёт «код → ученик» ведётся учителем вне системы). Диапазон на категорию — 10 000; при исчерпании расширяется `User.CODE_DIGITS` без смены схемы.

## Вход в систему

- `POST /api/v1/auth/token/` принимает `username` **или** `email` + пароль (`apps/accounts/backends.py`, регистронезависимо).
- У школьников email нет — вход строго по коду (`S0000` + пароль).

## Жизненные циклы

**Учитель** (модерация обязательна):

```mermaid
stateDiagram-v2
    [*] --> registered: регистрация: email, имя, пароль (дважды), школа
    registered --> email_verified: переход по ссылке из письма
    email_verified --> approved: подтверждение администратором
    approved --> [*]: доступ к основному функционалу
```

- `registered` → `email_verified`: поле `email_verified_at` (ссылка — подписанный токен `django.core.signing`, таблица токенов не нужна);
- `email_verified` → `approved`: поля `approved_at`, `approved_by` (действие «Подтвердить учётные записи» в админ-панели).

**Школьник** (модерации не требует):

```mermaid
stateDiagram-v2
    [*] --> created: QR-ссылка класса → показ кода S0000 → класс верен → пароль
    created --> [*]: учётка активна сразу
```

**Администратор**: создаётся только другим администратором в админ-панели Django (role=`admin`), без верификации/модерации.

**Неавторизованный пользователь**: сущности БД нет — анонимный доступ ограничивается на уровне permissions (например, страницы «логин» и «регистрация учителя»).

## Что пока не моделируется

- **Plant (паспорт растения)** — принадлежит приложению «Паспортизация» (`apps/plants`, команда 1); каркас app создан, модель будет добавлена там. После появления `watering`, `diary` и бот получат FK на неё.
- Отказ в модерации учителя (статус «отклонён»), перевод ученика между классами/школами — не описаны в требованиях; FK позволяют, политика не зафиксирована.

> Следующий шаг — эндпоинты сценариев: регистрация учителя с верификацией email, подтверждение модерации, QR-ссылка класса + выдача кода `S0000`, создание учётки школьника. Модель данных готова к ним.
