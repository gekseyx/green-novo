import json

from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import ClassMembership, School, SchoolMembership, User

from .models import HistoryEntry, Phenophase, Plant, PublicationStatus, Species, Status
from .serializers import (
    HistoryEntrySerializer,
    PhenophaseSerializer,
    PlantRejectionSerializer,
    PlantSerializer,
    PublicPlantSerializer,
    SpeciesSerializer,
    StatusSerializer,
)
from .services import plant_history_values, record_plant_changes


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
        )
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


class SpeciesViewSet(viewsets.ReadOnlyModelViewSet):
    """Справочник видов растений (нормы полива — контракт для watering)."""

    serializer_class = SpeciesSerializer
    permission_classes = [IsAuthenticated]
    queryset = Species.objects.filter(archived_at__isnull=True)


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
