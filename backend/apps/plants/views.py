import json

from django.core.exceptions import ValidationError as ModelValidationError
from django.db import IntegrityError, transaction
from django.db.models import Prefetch
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.filters import SearchFilter
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import ClassMembership, School, SchoolMembership, User

from .models import (
    HistoryEntry,
    Phenophase,
    Photo,
    Plant,
    PublicationStatus,
    Request,
    Species,
    Status,
)
from .serializers import (
    HistoryEntrySerializer,
    PhenophaseSerializer,
    PhotoSerializer,
    PhotoUploadSerializer,
    PlantRejectionSerializer,
    PlantSerializer,
    PublicMapPlantSerializer,
    PublicPlantSerializer,
    RequestApprovalSerializer,
    RequestRejectionSerializer,
    RequestSerializer,
    SpeciesSerializer,
    StatusSerializer,
)
from .services import (
    active_photos,
    plant_history_values,
    record_plant_changes,
    watering_defaults_for_species,
)


def user_school_ids(user) -> list[int]:
    if not user.is_authenticated or not user.is_active or user.is_archived:
        return []
    if user.role == User.Role.TEACHER and user.is_approved and not user.is_rejected:
        return list(
            SchoolMembership.objects.filter(
                teacher__user=user,
                teacher__archived_at__isnull=True,
                school__archived_at__isnull=True,
                archived_at__isnull=True,
            ).values_list("school_id", flat=True)
        )
    if user.role == User.Role.STUDENT:
        return list(
            ClassMembership.objects.filter(
                student__user=user,
                student__archived_at__isnull=True,
                archived_at__isnull=True,
                school_class__archived_at__isnull=True,
                school_class__school__archived_at__isnull=True,
            ).values_list("school_class__school_id", flat=True).distinct()
        )
    return []


def author_school(user) -> School | None:
    return School.objects.filter(pk__in=user_school_ids(user)).order_by("id").first()


class PlantViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = PlantSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [SearchFilter]
    search_fields = ["name", "species__name", "species__latin_name"]

    def is_public_view(self):
        return self.action in ("list", "retrieve") and (
            not self.request.user.is_authenticated
            or self.request.query_params.get("public") == "1"
        )

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [AllowAny()]
        return super().get_permissions()

    def get_serializer_class(self):
        if self.action == "map":
            return PublicMapPlantSerializer
        if self.is_public_view():
            return PublicPlantSerializer
        if self.action == "history":
            return HistoryEntrySerializer
        if self.action == "reject":
            return PlantRejectionSerializer
        return PlantSerializer

    def get_queryset(self):
        queryset = Plant.objects.filter(school__archived_at__isnull=True).select_related(
            "school", "project", "species", "status", "phenophase", "responsible_user"
        ).prefetch_related(Prefetch("photos", queryset=active_photos(), to_attr="visible_photos"))
        if self.is_public_view():
            return queryset.filter(
                archived_at__isnull=True, publication_status=PublicationStatus.PUBLISHED,
            )
        user = self.request.user
        if not user.is_authenticated or not user.is_active or user.is_archived:
            return queryset.none()
        if user.role != User.Role.ADMIN:
            queryset = queryset.filter(school_id__in=user_school_ids(user))
        include_archived = (
            self.action in ("list", "retrieve", "history")
            and self.request.query_params.get("include_archived") == "1"
        )
        if include_archived and user.role not in (User.Role.TEACHER, User.Role.ADMIN):
            raise PermissionDenied("Архив доступен только учителю школы или администратору.")
        if not include_archived and self.action not in ("archive", "restore"):
            queryset = queryset.filter(archived_at__isnull=True)
        publication_status = self.request.query_params.get("publication_status")
        if self.action == "list" and publication_status is not None:
            if publication_status not in PublicationStatus.values:
                raise ValidationError({"publication_status": "Неизвестный статус публикации."})
            queryset = queryset.filter(publication_status=publication_status)
        if self.request.method in ("POST", "PUT", "PATCH"):
            queryset = queryset.select_for_update(of=("self",))
        return queryset

    @extend_schema(responses=PublicMapPlantSerializer(many=True))
    @action(
        detail=False, methods=["get"], permission_classes=[AllowAny],
        authentication_classes=[], pagination_class=None, filter_backends=[],
    )
    def map(self, request):
        # Deliberately independent of the authenticated school queryset and filters.
        plants = Plant.objects.filter(
            publication_status=PublicationStatus.PUBLISHED,
            archived_at__isnull=True,
            school__archived_at__isnull=True,
        ).select_related("school", "species", "status").only(
            "id", "name", "latitude", "longitude",
            "school__name", "species__name", "status__name", "status__color",
        ).order_by("id")
        return Response(self.get_serializer(plants, many=True).data)

    def create(self, request, *args, **kwargs):
        school = author_school(request.user)
        if school is None:
            return Response(
                {"detail": "Пользователь не закреплён ни за одной школой."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = self.get_serializer(data=request.data)
        serializer.context["school"] = school
        serializer.is_valid(raise_exception=True)
        extra = {"school": school}
        if serializer.validated_data.get("status") is None:
            default_status = Status.objects.order_by("order", "id").first()
            if default_status is None:
                raise ValidationError(
                    {"detail": "Справочник статусов пуст: выполните seed_plants_reference."}
                )
            extra["status"] = default_status
        serializer.save(**extra)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        plant = self.get_object()
        if plant.publication_status == PublicationStatus.PUBLISHED:
            self.require_moderator()
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        before = plant_history_values(serializer.instance)
        plant = serializer.save()
        record_plant_changes(plant, before, self.request.user)

    def require_moderator(self):
        if self.request.user.role not in (User.Role.TEACHER, User.Role.ADMIN):
            raise PermissionDenied("Действие доступно только учителю школы или администратору.")

    def transition(self, plant, source, target):
        if plant.publication_status != source:
            raise ValidationError({"detail": f"Действие возможно только из статуса «{source}»."})
        if target in (PublicationStatus.PENDING, PublicationStatus.PUBLISHED):
            if plant.photos.filter(
                archived_at__isnull=True, has_children=True, consent=False,
            ).exists():
                raise ValidationError(
                    {"detail": "На фото с детьми отсутствует согласие родителей."}
                )
        before = plant_history_values(plant)
        plant.publication_status = target
        plant.save(update_fields=["publication_status", "updated_at"])
        record_plant_changes(plant, before, self.request.user)

    @extend_schema(request=None, responses=PlantSerializer)
    @action(detail=True, methods=["post"])
    @transaction.atomic
    def submit(self, request, pk=None):
        plant = self.get_object()
        self.transition(plant, PublicationStatus.DRAFT, PublicationStatus.PENDING)
        return Response(PlantSerializer(plant, context=self.get_serializer_context()).data)

    @extend_schema(request=None, responses=PlantSerializer)
    @action(detail=True, methods=["post"])
    @transaction.atomic
    def publish(self, request, pk=None):
        plant = self.get_object()
        self.require_moderator()
        self.transition(plant, PublicationStatus.PENDING, PublicationStatus.PUBLISHED)
        return Response(PlantSerializer(plant, context=self.get_serializer_context()).data)

    @extend_schema(request=PlantRejectionSerializer, responses=PlantSerializer)
    @action(detail=True, methods=["post"])
    @transaction.atomic
    def reject(self, request, pk=None):
        plant = self.get_object()
        self.require_moderator()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.transition(plant, PublicationStatus.PENDING, PublicationStatus.DRAFT)
        HistoryEntry.objects.create(
            object_type=HistoryEntry.ObjectType.PLANT, object_id=plant.pk,
            field="moderation_reason", new_value=json.dumps(
                serializer.validated_data, ensure_ascii=False,
            ), user=request.user,
        )
        return Response(PlantSerializer(plant, context=self.get_serializer_context()).data)

    @extend_schema(request=None, responses=PlantSerializer)
    @action(detail=True, methods=["post"])
    @transaction.atomic
    def archive(self, request, pk=None):
        plant = self.get_object()
        self.require_moderator()
        if plant.is_archived:
            raise ValidationError({"detail": "Растение уже в архиве."})
        before = plant_history_values(plant)
        plant.archive()
        record_plant_changes(plant, before, request.user)
        return Response(PlantSerializer(plant, context=self.get_serializer_context()).data)

    @extend_schema(request=None, responses=PlantSerializer)
    @action(detail=True, methods=["post"])
    @transaction.atomic
    def restore(self, request, pk=None):
        plant = self.get_object()
        self.require_moderator()
        if not plant.is_archived:
            raise ValidationError({"detail": "Растение не находится в архиве."})
        before = plant_history_values(plant)
        plant.restore()
        record_plant_changes(plant, before, request.user)
        return Response(PlantSerializer(plant, context=self.get_serializer_context()).data)

    @extend_schema(methods=["GET"], responses=PhotoSerializer(many=True))
    @extend_schema(
        methods=["POST"], request=PhotoUploadSerializer, responses={201: PhotoSerializer},
    )
    @action(
        detail=True, methods=["get", "post"], parser_classes=[MultiPartParser, FormParser],
        pagination_class=None,
    )
    @transaction.atomic
    def photos(self, request, pk=None):
        plant = self.get_object()
        if request.method == "GET":
            return Response(PhotoSerializer(
                active_photos().filter(plant=plant), many=True,
                context=self.get_serializer_context(),
            ).data)
        if plant.photos.filter(archived_at__isnull=True).count() >= 10:
            raise ValidationError({"detail": "У растения может быть не более 10 активных фото."})
        serializer = PhotoUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        photo = serializer.save(plant=plant, author=request.user)
        return Response(
            PhotoSerializer(photo, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        plant = self.get_object()
        entries = HistoryEntry.objects.filter(
            object_type=HistoryEntry.ObjectType.PLANT, object_id=plant.pk,
        ).select_related("user").order_by("-created_at", "-pk")
        page = self.paginate_queryset(entries)
        if page is not None:
            return self.get_paginated_response(self.get_serializer(page, many=True).data)
        return Response(self.get_serializer(entries, many=True).data)


class PhotoViewSet(viewsets.GenericViewSet):
    serializer_class = PhotoSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = Photo.objects.filter(
            plant__isnull=False, plant__archived_at__isnull=True,
            plant__school__archived_at__isnull=True,
        ).select_related("plant")
        user = self.request.user
        if not user.is_authenticated:
            if self.action == "content":
                return queryset.filter(
                    plant__publication_status=PublicationStatus.PUBLISHED,
                    archived_at__isnull=True,
                ).exclude(has_children=True, consent=False)
            return queryset.none()
        if not user.is_active or user.is_archived:
            return queryset.none()
        if user.role != User.Role.ADMIN:
            queryset = queryset.filter(plant__school_id__in=user_school_ids(user))
        if self.action == "content":
            queryset = queryset.filter(archived_at__isnull=True).exclude(
                has_children=True, consent=False,
            )
        return queryset

    @extend_schema(request=None, responses=PhotoSerializer)
    @action(detail=True, methods=["post"])
    @transaction.atomic
    def archive(self, request, pk=None):
        photo = self.get_object()
        if request.user.role not in (User.Role.TEACHER, User.Role.ADMIN):
            raise PermissionDenied(
                "Архивировать фото может только учитель школы или администратор.",
            )
        get_object_or_404(
            Plant.objects.select_for_update(), pk=photo.plant_id, archived_at__isnull=True,
        )
        photo = get_object_or_404(self.get_queryset().select_for_update(of=("self",)), pk=pk)
        if photo.is_archived:
            raise ValidationError({"detail": "Фото уже в архиве."})
        photo.archive()
        return Response(self.get_serializer(photo).data)

    @extend_schema(responses={
        (200, "image/png"): bytes, (200, "image/jpeg"): bytes, (200, "image/webp"): bytes,
    })
    @action(detail=True, methods=["get"], permission_classes=[AllowAny])
    def content(self, request, pk=None):
        photo = self.get_object()
        field = photo.thumbnail if request.query_params.get("thumbnail") == "1" else photo.file
        if not field:
            raise NotFound("Файл фото недоступен.")
        try:
            response = FileResponse(field.open("rb"))
        except FileNotFoundError as exc:
            raise NotFound("Файл фото недоступен.") from exc
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response


@extend_schema_view(
    list=extend_schema(parameters=[
        OpenApiParameter(
            name="mine", type=str, location=OpenApiParameter.QUERY,
            required=False, enum=["0", "1"],
            description=(
                "Только список: 1 — заявки текущего пользователя в доступных школах; "
                "0 или отсутствие параметра — заявки всех авторов в доступных школах."
            ),
        ),
        OpenApiParameter(
            name="type", type=str, location=OpenApiParameter.QUERY,
            required=False, enum=Request.Type.values,
            description="Только список: фильтр по типу заявки.",
        ),
        OpenApiParameter(
            name="status", type=str, location=OpenApiParameter.QUERY,
            required=False, enum=Request.Status.values,
            description="Только список: фильтр по статусу заявки.",
        ),
    ]),
)
class RequestViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = RequestSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = Request.objects.filter(
            archived_at__isnull=True, school__archived_at__isnull=True,
        ).select_related("school__responsible_teacher", "author", "curator")
        user = self.request.user
        if not user.is_authenticated or not user.is_active or user.is_archived:
            return queryset.none()
        if user.role != User.Role.ADMIN:
            queryset = queryset.filter(school_id__in=user_school_ids(user))
        if self.action == "list":
            mine = self.request.query_params.get("mine")
            if mine is not None and mine not in ("0", "1"):
                raise ValidationError({"mine": "Допустимые значения: 0 или 1."})
            if mine == "1":
                queryset = queryset.filter(author=user)
        requested_type = self.request.query_params.get("type")
        if self.action == "list" and requested_type is not None:
            if requested_type not in Request.Type.values:
                raise ValidationError({"type": "Неизвестный тип заявки."})
            queryset = queryset.filter(type=requested_type)
        requested_status = self.request.query_params.get("status")
        if self.action == "list" and requested_status is not None:
            if requested_status not in Request.Status.values:
                raise ValidationError({"status": "Неизвестный статус заявки."})
            queryset = queryset.filter(status=requested_status)
        if self.request.method == "POST":
            queryset = queryset.select_for_update(of=("self",))
        return queryset

    def get_serializer_context(self):
        context = super().get_serializer_context()
        plants = Plant.objects.filter(
            archived_at__isnull=True, school__archived_at__isnull=True,
        )
        user = self.request.user
        if not user.is_authenticated or user.role != User.Role.ADMIN:
            plants = plants.filter(school_id__in=user_school_ids(user))
        context["request_plants"] = plants
        return context

    def lock_plants(self, ids):
        return {
            plant.pk: plant for plant in Plant.objects.filter(
                pk__in=[pk for pk in ids if pk is not None],
            ).order_by("pk").select_for_update()
        }

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        if request.user.role not in (User.Role.TEACHER, User.Role.STUDENT):
            raise PermissionDenied("Создать заявку может только участник школы.")
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        references = {
            field: serializer.validated_data[field] for field in ("plant", "new_plant")
            if serializer.validated_data.get(field) is not None
        }
        locked = self.lock_plants([plant.pk for plant in references.values()])
        for field, original in references.items():
            plant = locked.get(original.pk)
            if plant is None or plant.is_archived or plant.school_id != original.school_id:
                raise NotFound("Растение недоступно.")
            serializer.validated_data[field] = plant
        plant = serializer.validated_data.get("plant")
        school = plant.school if plant is not None else author_school(request.user)
        if school is None:
            raise ValidationError({"detail": "Пользователь не закреплён ни за одной школой."})
        item = Request(**serializer.validated_data, school=school, author=request.user)
        try:
            item.clean()
        except ModelValidationError as exc:
            raise ValidationError(exc.message_dict) from exc
        try:
            with transaction.atomic():
                serializer.save(school=school, author=request.user)
        except IntegrityError as exc:
            if item.type == Request.Type.REPLACEMENT and Request.objects.filter(
                type=Request.Type.REPLACEMENT, status=Request.Status.PENDING, plant=plant,
            ).exists():
                raise ValidationError(
                    {"plant": "У этого растения уже есть открытая заявка на замену."}
                ) from exc
            raise
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def require_curator(self, item):
        user = self.request.user
        if user.role == User.Role.ADMIN:
            return
        if (
            user.role != User.Role.TEACHER
            or item.school.responsible_teacher_id is None
            or item.school.responsible_teacher.user_id != user.pk
        ):
            raise PermissionDenied(
                "Решение принимает ответственный учитель школы или администратор."
            )

    def finish_decision(self, item, target, plant, reason=""):
        item.status = target
        item.curator = self.request.user
        item.resolved_at = timezone.now()
        item.decision_reason = reason.strip()
        item.save(update_fields=[
            "status", "curator", "resolved_at", "decision_reason", "new_plant", "updated_at",
        ])
        if plant is not None:
            HistoryEntry.objects.create(
                object_type=HistoryEntry.ObjectType.PLANT, object_id=plant.pk,
                field="request_status", old_value=Request.Status.PENDING, new_value=target,
                user=self.request.user,
            )
            if item.decision_reason:
                HistoryEntry.objects.create(
                    object_type=HistoryEntry.ObjectType.PLANT, object_id=plant.pk,
                    field="request_decision_reason", old_value="",
                    new_value=item.decision_reason, user=self.request.user,
                )

    def pending_item(self):
        item = self.get_object()
        self.require_curator(item)
        if item.status != Request.Status.PENDING:
            raise ValidationError({"detail": "Решение по заявке уже принято."})
        return item

    @extend_schema(request=RequestApprovalSerializer, responses=RequestSerializer)
    @action(detail=True, methods=["post"])
    @transaction.atomic
    def approve(self, request, pk=None):
        item = self.pending_item()
        context = self.get_serializer_context()
        context["plant_request"] = item
        serializer = RequestApprovalSerializer(data=request.data, context=context)
        serializer.is_valid(raise_exception=True)
        selected_new = serializer.validated_data.get("new_plant")
        new_plant_id = selected_new.pk if selected_new is not None else item.new_plant_id
        locked = self.lock_plants([item.plant_id, new_plant_id])
        plant = locked.get(item.plant_id)
        if plant is not None and (plant.is_archived or plant.school_id != item.school_id):
            raise ValidationError({"plant": "Растение в архиве или не принадлежит школе заявки."})
        before = plant_history_values(plant) if plant is not None else None
        if item.type == Request.Type.REPLACEMENT:
            if plant is None:
                raise ValidationError({"plant": "Для замены необходимо растение."})
            new_plant = locked.get(new_plant_id)
            if new_plant_id is not None and (new_plant is None or new_plant.is_archived):
                raise ValidationError({"new_plant": "Новое растение недоступно."})
            if new_plant is not None:
                if new_plant.school_id != item.school_id or new_plant.pk == plant.pk:
                    raise ValidationError(
                        {"new_plant": "Новое растение должно быть другим в той же школе."}
                    )
                item.new_plant = new_plant
            replacement_status = Status.objects.filter(name="Требуется замена").first()
            if replacement_status is None:
                raise ValidationError({"detail": "В справочнике нет статуса «Требуется замена»."})
            plant.status = replacement_status
            plant.save(update_fields=["status", "updated_at"])
            plant.archive()
        elif item.type == Request.Type.WATERING_CANCEL:
            # Решение по отмене полива только фиксирует статус заявки. Сама
            # отмена записи полива — зона ответственности модуля watering.
            if plant is None:
                raise ValidationError({"plant": "Для отмены полива необходимо растение."})
        else:
            if item.type == Request.Type.CORRECTION and plant is None:
                raise ValidationError({"plant": "Для исправления необходимо растение."})
            species = serializer.validated_data.get("species_id")
            if species is not None:
                species = Species.objects.select_for_update().get(pk=species.pk)
                if species.is_archived:
                    raise ValidationError({"species_id": "Вид находится в архиве."})
            else:
                name = item.proposed_species.strip()
                if not name:
                    raise ValidationError({"species_id": "Выберите вид или укажите его в заявке."})
                defaults = {
                    "name": name,
                    "group_and_form": item.group_and_form.strip(),
                    **watering_defaults_for_species(
                        item.group_and_form,
                        interval_days=item.watering_interval_days,
                        norm_ml=item.watering_norm_ml,
                    ),
                }
                species, _ = Species.objects.select_for_update().get_or_create(
                    name_key=name.casefold(), archived_at__isnull=True, defaults=defaults,
                )
            if plant is not None:
                plant.species = species
                plant.save(update_fields=["species", "updated_at"])
        if plant is not None:
            record_plant_changes(plant, before, request.user)
        self.finish_decision(
            item, Request.Status.APPROVED, plant,
            reason=serializer.validated_data.get("reason", ""),
        )
        return Response(self.get_serializer(item).data)

    @extend_schema(request=RequestRejectionSerializer, responses=RequestSerializer)
    @action(detail=True, methods=["post"])
    @transaction.atomic
    def reject(self, request, pk=None):
        item = self.pending_item()
        serializer = RequestRejectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        plant = (
            Plant.objects.select_for_update().get(pk=item.plant_id)
            if item.plant_id is not None else None
        )
        self.finish_decision(
            item, Request.Status.REJECTED, plant,
            reason=serializer.validated_data["reason"],
        )
        return Response(self.get_serializer(item).data)


class SpeciesViewSet(viewsets.ReadOnlyModelViewSet):
    """Справочник видов растений (нормы полива — контракт для watering)."""

    serializer_class = SpeciesSerializer
    permission_classes = [IsAuthenticated]
    queryset = Species.objects.filter(archived_at__isnull=True)
    filter_backends = [SearchFilter]
    search_fields = ["name", "latin_name"]


class StatusViewSet(viewsets.ReadOnlyModelViewSet):
    """Справочник статусов состояния растения (цвет метки на карте)."""

    serializer_class = StatusSerializer
    permission_classes = [IsAuthenticated]
    queryset = Status.objects.all()


class PhenophaseViewSet(viewsets.ReadOnlyModelViewSet):
    """Справочник фенофаз."""

    serializer_class = PhenophaseSerializer
    permission_classes = [IsAuthenticated]
    queryset = Phenophase.objects.all()
