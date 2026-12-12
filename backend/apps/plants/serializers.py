import warnings
from io import BytesIO
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.urls import reverse
from drf_spectacular.utils import extend_schema_field
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework import serializers
from rest_framework.exceptions import NotFound

from .models import HistoryEntry, Phenophase, Photo, Plant, Project, Request, Species, Status
from .services import active_photos

User = get_user_model()


class SpeciesSerializer(serializers.ModelSerializer):
    """Справочник видов растений (read-only API; пополнение — через заявки)."""

    class Meta:
        model = Species
        fields = [
            "id", "name", "latin_name", "watering_note", "watering_interval_days",
            "watering_norm_ml", "watering_time", "group_and_form", "risks", "safety",
            "mesozone_codes",
        ]
        read_only_fields = fields


class SchoolPlantField(serializers.PrimaryKeyRelatedField):
    def get_queryset(self):
        return self.context["request_plants"]

    def to_internal_value(self, data):
        try:
            return super().to_internal_value(data)
        except serializers.ValidationError as exc:
            if exc.get_codes() == ["does_not_exist"]:
                raise NotFound("Растение недоступно.") from exc
            raise


class RequestSerializer(serializers.ModelSerializer):
    plant = SchoolPlantField(queryset=Plant.objects.none(), required=False, allow_null=True)
    new_plant = SchoolPlantField(queryset=Plant.objects.none(), required=False, allow_null=True)
    author_role = serializers.CharField(source="author.role", read_only=True)
    curator_role = serializers.CharField(source="curator.role", read_only=True, default=None)

    class Meta:
        model = Request
        fields = [
            "id", "type", "school", "plant", "new_plant", "proposed_species",
            "group_and_form", "watering_interval_days", "watering_norm_ml", "photo_file",
            "problem_description", "author_role", "curator_role", "status", "resolved_at",
            "decision_reason", "created_at", "updated_at", "archived_at",
        ]
        read_only_fields = [
            "id", "school", "author_role", "curator_role", "status", "resolved_at",
            "decision_reason", "created_at", "updated_at", "archived_at",
        ]
        # Уникальность замены проверяется через clean() под блокировкой растения.
        validators = []

    def validate(self, attrs):
        kind = attrs["type"]
        plant = attrs.get("plant")
        new_plant = attrs.get("new_plant")
        if kind in (
            Request.Type.CORRECTION,
            Request.Type.REPLACEMENT,
            Request.Type.WATERING_CANCEL,
        ) and plant is None:
            raise serializers.ValidationError({"plant": "Укажите растение."})
        if kind == Request.Type.NEW_SPECIES and not attrs.get("proposed_species"):
            raise serializers.ValidationError({"proposed_species": "Укажите предложенный вид."})
        if new_plant is not None:
            if kind != Request.Type.REPLACEMENT:
                raise serializers.ValidationError({"new_plant": "Только для заявки на замену."})
            if new_plant.school_id != plant.school_id:
                raise NotFound("Новое растение принадлежит другой школе.")
            if new_plant.pk == plant.pk:
                raise serializers.ValidationError({"new_plant": "Выберите другое растение."})
        return attrs


class RequestApprovalSerializer(serializers.Serializer):
    species_id = serializers.PrimaryKeyRelatedField(
        queryset=Species.objects.filter(archived_at__isnull=True), required=False,
    )
    new_plant = SchoolPlantField(queryset=Plant.objects.none(), required=False)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=500)

    def validate(self, attrs):
        item = self.context["plant_request"]
        if item.type == Request.Type.REPLACEMENT and "species_id" in attrs:
            raise serializers.ValidationError({"species_id": "Не применяется к замене растения."})
        if item.type == Request.Type.WATERING_CANCEL and "species_id" in attrs:
            raise serializers.ValidationError({"species_id": "Не применяется к отмене полива."})
        if "new_plant" in attrs:
            if item.type != Request.Type.REPLACEMENT:
                raise serializers.ValidationError({"new_plant": "Только для заявки на замену."})
            plant = attrs["new_plant"]
            if plant.school_id != item.school_id:
                raise NotFound("Новое растение принадлежит другой школе.")
            if plant.pk == item.plant_id:
                raise serializers.ValidationError({"new_plant": "Выберите другое растение."})
        return attrs


class RequestRejectionSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)


class StatusSerializer(serializers.ModelSerializer):
    """Справочник статусов состояния (название/цвет — метка на карте)."""

    class Meta:
        model = Status
        fields = ["id", "name", "color", "order"]
        read_only_fields = fields


class PhenophaseSerializer(serializers.ModelSerializer):
    """Справочник фенофаз."""

    class Meta:
        model = Phenophase
        fields = ["id", "name", "order"]
        read_only_fields = fields


class ProjectBriefSerializer(serializers.ModelSerializer):
    """Краткое представление проекта для вложенных полей API."""

    class Meta:
        model = Project
        fields = ["id", "name"]
        read_only_fields = fields


class PhotoSerializer(serializers.ModelSerializer):
    file = serializers.SerializerMethodField()
    thumbnail = serializers.SerializerMethodField()

    class Meta:
        model = Photo
        fields = [
            "id", "file", "thumbnail", "taken_at", "has_children", "consent",
            "created_at", "archived_at",
        ]
        read_only_fields = fields

    def get_file(self, obj) -> str:
        return reverse("plant-photos-content", args=[obj.pk])

    def get_thumbnail(self, obj) -> str:
        return f"{self.get_file(obj)}?thumbnail=1" if obj.thumbnail else self.get_file(obj)


class PhotoUploadSerializer(serializers.ModelSerializer):
    file = serializers.FileField()

    class Meta:
        model = Photo
        fields = ["file", "taken_at", "has_children", "consent"]

    def validate_file(self, value):
        if value.size > 10 * 1024 * 1024:
            raise serializers.ValidationError("Размер фото не должен превышать 10 МБ.")
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(value) as source:
                    image_format = source.format
                    if image_format not in ("JPEG", "PNG", "WEBP"):
                        raise serializers.ValidationError("Допустимы только JPEG, PNG и WebP.")
                    source.verify()
                value.seek(0)
                with Image.open(value) as source:
                    source.load()
                    image = ImageOps.exif_transpose(source).convert(
                        "RGB" if image_format == "JPEG" else "RGBA",
                    )
                    # Перекодирование удаляет EXIF и скрытые данные из загруженного файла.
                    image.info.clear()
                    original = BytesIO()
                    image.save(original, format=image_format)
                    image.thumbnail((400, 400), Image.Resampling.LANCZOS)
                    preview = BytesIO()
                    image.save(preview, format="PNG")
        except (
            UnidentifiedImageError, OSError, ValueError, SyntaxError,
            Image.DecompressionBombError, Image.DecompressionBombWarning,
        ) as exc:
            raise serializers.ValidationError(
                "Загрузите корректное изображение JPEG, PNG или WebP.",
            ) from exc
        name = uuid4().hex
        extension = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}[image_format]
        self.thumbnail = ContentFile(preview.getvalue(), name=f"{name}.png")
        return ContentFile(original.getvalue(), name=f"{name}.{extension}")

    def validate(self, attrs):
        if attrs.get("has_children", False) and not attrs.get("consent", False):
            raise serializers.ValidationError(
                {"consent": "Для фото с детьми обязательно согласие родителей."},
            )
        return attrs

    def create(self, validated_data):
        photo = Photo(**validated_data, thumbnail=self.thumbnail)
        try:
            photo.save()
        except Exception:
            for field in (photo.file, photo.thumbnail):
                if field and field._committed:
                    field.delete(save=False)
            raise
        return photo


class PlantSerializer(serializers.ModelSerializer):
    """
    Карточка растения.

    Чтение — вложенные представления связанных объектов (school, species
    с нормами полива, status с цветом метки, phenophase, project); запись —
    через поля species_id / status_id / phenophase_id / project_id.

    Школа не редактируется: подставляется из профиля автора при создании
    (perform_create во view, в сериализатор приходит через context["school"]).
    Даты последнего полива и удобрения — read-only проекции из журналов
    watering/diary (docs/plants/02-data-model.md).
    """

    school = serializers.SerializerMethodField()
    photos = serializers.SerializerMethodField()
    project = ProjectBriefSerializer(read_only=True)
    project_id = serializers.PrimaryKeyRelatedField(
        queryset=Project.objects.filter(archived_at__isnull=True),
        source="project",
        write_only=True,
        required=False,
        allow_null=True,
    )
    species = SpeciesSerializer(read_only=True)
    species_id = serializers.PrimaryKeyRelatedField(
        queryset=Species.objects.filter(archived_at__isnull=True),
        source="species",
        write_only=True,
        required=False,
        allow_null=True,
    )
    status = StatusSerializer(read_only=True)
    status_id = serializers.PrimaryKeyRelatedField(
        queryset=Status.objects.all(),
        source="status",
        write_only=True,
        required=False,
    )
    phenophase = PhenophaseSerializer(read_only=True)
    phenophase_id = serializers.PrimaryKeyRelatedField(
        queryset=Phenophase.objects.all(),
        source="phenophase",
        write_only=True,
        required=False,
        allow_null=True,
    )
    responsible_user = serializers.SerializerMethodField()
    responsible_user_id = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(archived_at__isnull=True),
        source="responsible_user",
        write_only=True,
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Plant
        fields = [
            "id", "school", "project", "project_id", "species", "species_id",
            "status", "status_id", "phenophase", "phenophase_id",
            "responsible_user", "responsible_user_id",
            "name", "place_description", "planting_date",
            "last_watering_at", "last_pruning_at", "last_fertilizing_at",
            "latitude", "longitude", "soil_type", "soil_moisture_target_percent",
            "is_outdoor", "use_weather_forecast", "publication_status", "photos",
            "created_at", "updated_at", "archived_at",
        ]
        read_only_fields = [
            "id", "school", "project", "species", "status", "phenophase",
            "responsible_user", "last_watering_at", "last_fertilizing_at",
            "created_at", "updated_at", "archived_at", "publication_status",
        ]

    @extend_schema_field(PhotoSerializer(many=True))
    def get_photos(self, obj: Plant) -> list[dict]:
        if obj.is_archived:
            return []
        photos = getattr(obj, "visible_photos", None)
        if photos is None:
            photos = active_photos().filter(plant=obj)
        return PhotoSerializer(photos, many=True, context=self.context).data

    def get_school(self, obj: Plant) -> dict:
        return {"id": obj.school_id, "name": obj.school.name}

    def get_responsible_user(self, obj: Plant) -> dict | None:
        # Краткое представление пользователя — как user_repr в accounts.
        user = obj.responsible_user
        if user is None:
            return None
        name = f"{user.last_name} {user.first_name}".strip()
        return {"user_id": user.pk, "username": user.username, "name": name or None}

    def validate(self, attrs):
        if "publication_status" in self.initial_data:
            raise serializers.ValidationError(
                {"publication_status": "Используйте действия submit, publish и reject."}
            )
        if (
            self.instance is not None
            and self.instance.species_id is None
            and attrs.get("species") is not None
        ):
            raise serializers.ValidationError(
                {"species_id": "Подтверждение неизвестного вида возможно только через заявку."}
            )
        # Проект привязывается только внутри своей школы. Школа карточки при
        # создании — из context["school"] (выставляет view), при обновлении —
        # сама карточка (школа не меняется).
        project = attrs.get("project", serializers.empty)
        if project not in (None, serializers.empty):
            if self.instance is not None:
                school = self.instance.school
            else:
                school = self.context.get("school")
            if school is not None and project.school_id != school.id:
                raise serializers.ValidationError(
                    {"project_id": "Проект принадлежит другой школе."}
                )
        return attrs


class PublicPlantSerializer(PlantSerializer):
    class Meta(PlantSerializer.Meta):
        fields = [
            field for field in PlantSerializer.Meta.fields
            if field not in ("responsible_user", "responsible_user_id")
        ]


class MapNameSerializer(serializers.Serializer):
    name = serializers.CharField(read_only=True)


class MapStatusSerializer(MapNameSerializer):
    color = serializers.CharField(read_only=True)


class PublicMapPlantSerializer(serializers.ModelSerializer):
    """Explicit public allowlist: no school IDs, people or photo URLs."""

    school = MapNameSerializer(read_only=True)
    species = MapNameSerializer(read_only=True, allow_null=True)
    status = MapStatusSerializer(read_only=True)

    class Meta:
        model = Plant
        fields = ["id", "name", "latitude", "longitude", "status", "species", "school"]
        read_only_fields = fields


class PlantRejectionSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)
    comment = serializers.CharField(max_length=2000)


class HistoryEntrySerializer(serializers.ModelSerializer):
    user_role = serializers.CharField(source="user.role", read_only=True)

    class Meta:
        model = HistoryEntry
        fields = [
            "id", "object_type", "object_id", "field", "old_value", "new_value",
            "user_role", "created_at",
        ]
        read_only_fields = fields
