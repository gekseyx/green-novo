"""
Модели блока «Паспортизация» (команда 1).

Согласованная модель данных — docs/plants/02-data-model.md. Контрактные
поля для модулей watering/diary/бота: Plant.id (int PK), school, species
(нормы полива вида), status (название/цвет), phenophase, planting_date,
latitude/longitude, soil_type, soil_moisture_target_percent,
use_weather_forecast, is_outdoor.

Правила платформы: важные данные архивируются (archive()), а не удаляются;
справочники Status/Phenophase/HistoryEntry архивными не считаются, но
наследуют core.BaseModel с archived_at — это допустимо (поле просто не
используется). Справочник РАЙОН здесь сознательно не моделируется: он
переезжает в accounts вместе с расширением School (решение владельца
от 07.12.2026).
"""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models

from core.models import BaseModel

hex_color_validator = RegexValidator(
    regex=r"^#[0-9a-fA-F]{6}$",
    message="Цвет задаётся в формате #rrggbb (например, #4caf50).",
)


class PublicationStatus(models.TextChoices):
    """Единый жизненный цикл публикации карточек (черновик → на модерации → опубликован)."""

    DRAFT = "draft", "Черновик"
    PENDING = "pending", "На модерации"
    PUBLISHED = "published", "Опубликован"


class Species(BaseModel):
    """
    Справочник видов растений (ВИД_РАСТЕНИЯ).

    Свободный ввод вида в карточке запрещён: вид выбирается из этого
    справочника, а новый вид появляется только через заявку (Request) и
    решение куратора. Нормы полива (watering_interval_days, watering_time,
    watering_norm_ml) — контракт для модуля watering (SC-09): расписание
    может ссылаться на них как на источник нормы.
    """

    name = models.CharField("Название", max_length=200)
    name_key = models.CharField(max_length=600, editable=False, blank=True)
    latin_name = models.CharField("Латинское название", max_length=200, blank=True)
    watering_note = models.TextField("Заметка по поливу", blank=True)
    watering_interval_days = models.PositiveIntegerField(
        "Интервал полива, дней", null=True, blank=True
    )
    watering_norm_ml = models.PositiveIntegerField(
        "Норма полива, мл",
        null=True,
        blank=True,
        help_text="Объём воды на один полив",
    )
    watering_time = models.TimeField("Время полива", null=True, blank=True)
    group_and_form = models.CharField("Группа и форма", max_length=200, blank=True)
    risks = models.TextField("Риски", blank=True)
    safety = models.TextField("Безопасность", blank=True)
    mesozone_codes = models.CharField("Коды мезозон", max_length=200, blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Вид растения"
        verbose_name_plural = "Виды растений"
        constraints = [
            models.UniqueConstraint(
                fields=["name_key"], condition=models.Q(archived_at__isnull=True),
                name="plants_active_species_name_key",
            ),
        ]

    def clean(self):
        super().clean()
        self.name_key = self.name.strip().casefold()

    def save(self, *args, **kwargs):
        self.name_key = self.name.strip().casefold()
        if kwargs.get("update_fields") is not None and "name" in kwargs["update_fields"]:
            kwargs["update_fields"] = set(kwargs["update_fields"]) | {"name_key"}
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class Status(BaseModel):
    """
    Справочник состояний растения (СТАТУС_СОСТОЯНИЯ): «Здоровое»,
    «Нужен уход», «Требуется замена» и т. д. Цвет — метка на карте.

    Справочник не архивируемый по реестру (docs/plants/02-data-model.md);
    archived_at наследуется от BaseModel и просто не используется.
    """

    name = models.CharField("Название", max_length=100)
    color = models.CharField("Цвет", max_length=7, validators=[hex_color_validator])
    order = models.PositiveIntegerField("Порядок", default=0)

    class Meta:
        ordering = ["order", "name"]
        verbose_name = "Статус состояния"
        verbose_name_plural = "Статусы состояния"

    def __str__(self) -> str:
        return self.name


class Phenophase(BaseModel):
    """
    Справочник фенофаз растения (ФЕНОФАЗА): «Всходы», «Рост», «Цветение»,
    «Плодоношение», «Покой» и т. п. Текущая фенофаза карточки обновляется
    из записей дневника или вручную.
    """

    name = models.CharField("Название", max_length=100)
    order = models.PositiveIntegerField("Порядок", default=0)

    class Meta:
        ordering = ["order", "name"]
        verbose_name = "Фенофаза"
        verbose_name_plural = "Фенофазы"

    def __str__(self) -> str:
        return self.name


class Project(BaseModel):
    """Зелёный проект школы (ПРОЕКТ): посадка аллеи, клумбы и т. п."""

    class Status(models.TextChoices):
        IN_PROGRESS = "in_progress", "В работе"
        COMPLETED = "completed", "Завершён"
        NEEDS_CARE = "needs_care", "Нужен уход"

    school = models.ForeignKey(
        "accounts.School",
        on_delete=models.PROTECT,
        related_name="projects",
        verbose_name="Школа",
    )
    name = models.CharField("Название", max_length=200)
    description = models.TextField("Описание", blank=True)
    start_date = models.DateTimeField("Дата начала")
    end_date = models.DateTimeField("Дата окончания")
    status = models.CharField(
        "Статус", max_length=20, choices=Status.choices, default=Status.IN_PROGRESS
    )
    publication_status = models.CharField(
        "Статус публикации",
        max_length=20,
        choices=PublicationStatus.choices,
        default=PublicationStatus.DRAFT,
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Проект"
        verbose_name_plural = "Проекты"

    def __str__(self) -> str:
        return f"{self.name} ({self.school})"


class Plant(BaseModel):
    """
    Карточка растения (РАСТЕНИЕ) — контрактная модель платформы.

    Изменения — только через PR с ревью команды 1 и обновлением
    docs/02-api-contracts.md и docs/05-data-model.md.

    Ключевые правила (docs/plants/02-data-model.md):
      - школа подставляется из профиля автора при создании и не меняется;
      - вид — только из справочника Species; NULL = вид не подтверждён,
        переход NULL → значение выполняется через одобрение заявки;
      - last_watering_at / last_fertilizing_at — read-only проекции из
        WateringLog (watering) и записей дневника (diary), вручную и через
        API не редактируются;
      - записи не удаляются физически — архивирование archive()/restore().
    """

    school = models.ForeignKey(
        "accounts.School",
        on_delete=models.PROTECT,
        related_name="plants",
        verbose_name="Школа",
    )
    project = models.ForeignKey(
        Project,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="plants",
        verbose_name="Проект",
    )
    species = models.ForeignKey(
        Species,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="plants",
        verbose_name="Вид",
    )
    status = models.ForeignKey(
        Status,
        on_delete=models.PROTECT,
        related_name="plants",
        verbose_name="Статус состояния",
    )
    phenophase = models.ForeignKey(
        Phenophase,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="plants",
        verbose_name="Фенофаза",
    )
    # Ответственный ученик — привязка карточки к конкретному ученику
    # (требование владельца продукта от 08.12.2026). NULL: привязка
    # опциональна и делается после создания карточки.
    # TODO(plants): валидация «ученик состоит в классе той же школы» —
    # отдельная задача следующих PR.
    responsible_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="responsible_plants",
        verbose_name="Ответственный ученик",
    )
    name = models.CharField("Название", max_length=200)
    place_description = models.TextField("Описание места")
    planting_date = models.DateTimeField("Дата посадки")
    # Проекции из журналов ухода (watering/diary): вручную не редактируются.
    last_watering_at = models.DateTimeField("Дата последнего полива", null=True, blank=True)
    last_pruning_at = models.DateTimeField(
        "Дата последнего кронирования", null=True, blank=True
    )
    last_fertilizing_at = models.DateTimeField(
        "Дата последнего удобрения", null=True, blank=True
    )
    latitude = models.FloatField(
        "Широта", validators=[MinValueValidator(-90.0), MaxValueValidator(90.0)]
    )
    longitude = models.FloatField(
        "Долгота", validators=[MinValueValidator(-180.0), MaxValueValidator(180.0)]
    )
    soil_type = models.CharField("Тип почвы", max_length=100, blank=True)
    soil_moisture_target_percent = models.PositiveIntegerField(
        "Целевая влажность почвы, %",
        null=True,
        blank=True,
        validators=[MaxValueValidator(100)],
    )
    # Признак уличного размещения: дождь и прогноз применяются только к таким
    # растениям (запрос команды watering от 10.12.2026).
    is_outdoor = models.BooleanField(
        "На улице",
        default=True,
        help_text="Дождь и прогноз погоды учитываются только для уличных растений",
    )
    # Флаг учёта прогноза погоды при корректировке графика полива
    # (требование владельца от 07.12.2026, контракт для watering).
    use_weather_forecast = models.BooleanField("Учитывать прогноз погоды", default=True)
    publication_status = models.CharField(
        "Статус публикации",
        max_length=20,
        choices=PublicationStatus.choices,
        default=PublicationStatus.DRAFT,
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Растение"
        verbose_name_plural = "Растения"

    def __str__(self) -> str:
        return f"{self.name} ({self.school})"


class Photo(BaseModel):
    """
    Фотоматериалы растений и проектов (ФОТО).

    Хотя бы одна из связей (plant или project) обязательна — проверка в
    clean(). Публикация фото с детьми допускается только при consent=True
    (контроль — при модерации и публичной выдаче).
    """

    plant = models.ForeignKey(
        Plant,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="photos",
        verbose_name="Растение",
    )
    project = models.ForeignKey(
        Project,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="photos",
        verbose_name="Проект",
    )
    file = models.ImageField("Файл", upload_to="plants/photos/")
    thumbnail = models.ImageField("Превью", upload_to="plants/photos/thumbnails/", blank=True)
    taken_at = models.DateTimeField("Дата съёмки", null=True, blank=True)
    has_children = models.BooleanField("Дети на фото", default=False)
    consent = models.BooleanField("Согласие", default=False)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="plant_photos",
        verbose_name="Автор",
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Фото"
        verbose_name_plural = "Фотографии"

    def __str__(self) -> str:
        target = self.plant or self.project
        return f"Фото #{self.pk} ({target})"

    def clean(self) -> None:
        if self.plant_id is None and self.project_id is None:
            raise ValidationError("Фото должно быть привязано к растению или проекту.")


class Request(BaseModel):
    """
    Заявка куратору (ЗАЯВКА): новый вид, исправление карточки или замена
    растения. Статусы — единый словарь платформы pending/approved/rejected.

    Маршрутизация — по школе заявки: куратор видит заявки своей школы.
    Переход вида растения NULL → значение выполняется только через
    одобрение заявки. У растения не более одной открытой (pending) заявки
    на замену — проверка в clean().
    """

    class Type(models.TextChoices):
        NEW_SPECIES = "new_species", "Новый вид"
        CORRECTION = "correction", "Исправление карточки"
        REPLACEMENT = "replacement", "Замена растения"
        WATERING_CANCEL = "watering_cancel", "Отмена полива"

    class Status(models.TextChoices):
        PENDING = "pending", "На рассмотрении"
        APPROVED = "approved", "Одобрена"
        REJECTED = "rejected", "Отклонена"

    type = models.CharField("Тип", max_length=20, choices=Type.choices)
    school = models.ForeignKey(
        "accounts.School",
        on_delete=models.PROTECT,
        related_name="plant_requests",
        verbose_name="Школа",
    )
    plant = models.ForeignKey(
        Plant,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="requests",
        verbose_name="Растение",
    )
    new_plant = models.ForeignKey(
        Plant,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="replacement_requests",
        verbose_name="Новое растение",
    )
    proposed_species = models.CharField("Предложенный вид", max_length=200, blank=True)
    group_and_form = models.CharField(
        "Группа и форма предложенного вида", max_length=200, blank=True,
    )
    watering_interval_days = models.PositiveIntegerField(
        "Интервал полива, дней",
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
    )
    watering_norm_ml = models.PositiveIntegerField(
        "Норма полива, мл",
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
        help_text="Объём воды на один полив",
    )
    photo_file = models.ImageField("Файл фото", upload_to="plants/requests/", blank=True)
    problem_description = models.TextField("Описание проблемы")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="authored_plant_requests",
        verbose_name="Автор",
    )
    curator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="curated_plant_requests",
        verbose_name="Куратор",
    )
    status = models.CharField(
        "Статус", max_length=20, choices=Status.choices, default=Status.PENDING
    )
    resolved_at = models.DateTimeField("Дата решения", null=True, blank=True)
    decision_reason = models.CharField(
        "Причина решения", max_length=500, blank=True, default="",
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Заявка"
        verbose_name_plural = "Заявки"
        constraints = [
            models.UniqueConstraint(
                fields=["plant"],
                condition=models.Q(type="replacement", status="pending"),
                name="plants_one_pending_replacement",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_type_display()} #{self.pk} ({self.get_status_display()})"

    def clean(self) -> None:
        # Отмена полива всегда относится к конкретному растению.
        if self.type == self.Type.WATERING_CANCEL and self.plant_id is None:
            raise ValidationError({"plant": "Укажите растение."})

        # У растения не более одной открытой заявки на замену.
        if (
            self.type == self.Type.REPLACEMENT
            and self.status == self.Status.PENDING
            and self.plant_id is not None
        ):
            duplicate = (
                Request.objects.filter(
                    type=self.Type.REPLACEMENT,
                    status=self.Status.PENDING,
                    plant_id=self.plant_id,
                )
                .exclude(pk=self.pk)
                .exists()
            )
            if duplicate:
                raise ValidationError(
                    {"plant": "У этого растения уже есть открытая заявка на замену."}
                )


class HistoryEntry(BaseModel):
    """
    Журнал изменений карточек растений и проектов (ИСТОРИЯ_ИЗМЕНЕНИЙ).

    Полиморфная связь логическая: object_type + object_id без FK;
    целостность контролируется кодом приложения. Момент изменения —
    created_at базовой модели.
    """

    class ObjectType(models.TextChoices):
        PLANT = "plant", "Растение"
        PROJECT = "project", "Проект"

    object_type = models.CharField("Тип объекта", max_length=20, choices=ObjectType.choices)
    object_id = models.PositiveBigIntegerField("ID объекта")
    field = models.CharField("Поле", max_length=100)
    old_value = models.TextField("Старое значение", blank=True)
    new_value = models.TextField("Новое значение", blank=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="plant_history_entries",
        verbose_name="Пользователь",
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Запись истории изменений"
        verbose_name_plural = "История изменений"

    def __str__(self) -> str:
        return f"{self.get_object_type_display()} #{self.object_id}: {self.field}"
