from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import HistoryEntry, Phenophase, Plant, Project, Species, Status

User = get_user_model()


class SpeciesSerializer(serializers.ModelSerializer):
    """Справочник видов растений (read-only API; пополнение — через заявки)."""

    class Meta:
        model = Species
        fields = [
            "id", "name", "latin_name", "watering_note", "watering_interval_days",
            "watering_time", "group_and_form", "risks", "safety", "mesozone_codes",
        ]
        read_only_fields = fields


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
            "use_weather_forecast", "publication_status",
            "created_at", "updated_at", "archived_at",
        ]
        read_only_fields = [
            "id", "school", "project", "species", "status", "phenophase",
            "responsible_user", "last_watering_at", "last_fertilizing_at",
            "created_at", "updated_at", "archived_at", "publication_status",
        ]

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
