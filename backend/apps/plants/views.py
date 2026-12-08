from rest_framework import mixins, status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import ClassMembership, School, SchoolMembership, User

from .models import Phenophase, Plant, Species, Status
from .serializers import (
    PhenophaseSerializer,
    PlantSerializer,
    SpeciesSerializer,
    StatusSerializer,
)


def user_school_ids(user) -> list[int]:
    """
    Школы пользователя по привязкам accounts: учитель — закрепления
    (SchoolMembership), ученик — школы его классов/групп (ClassMembership).
    У администратора привязок нет — он видит все школы на уровне view.
    """
    teacher_profile = getattr(user, "teacher_profile", None)
    if teacher_profile is not None:
        return list(
            SchoolMembership.objects.filter(
                teacher=teacher_profile, archived_at__isnull=True
            ).values_list("school_id", flat=True)
        )
    student_profile = getattr(user, "student_profile", None)
    if student_profile is not None:
        return list(
            ClassMembership.objects.filter(
                student=student_profile,
                archived_at__isnull=True,
                school_class__archived_at__isnull=True,
            )
            .values_list("school_class__school_id", flat=True)
            .distinct()
        )
    return []


def author_school(user) -> School | None:
    """
    Школа карточки при создании — первая действующая школа пользователя
    (docs/plants/04-internals.md: «из контекста пользователя»). Выбор школы
    при нескольких закреплениях — отдельная задача следующих PR.
    """
    ids = user_school_ids(user)
    if not ids:
        return None
    return School.objects.filter(pk__in=ids, archived_at__isnull=True).order_by("id").first()


class PlantViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """
    CRUD карточек растений на /api/v1/plants/ (list/retrieve/create/update).

    Изоляция по школе: пользователь видит и изменяет только растения своих
    школ; администратор — все. Чужая карточка недоступна (404, так как
    queryset уже отфильтрован). Удаления нет: важные данные архивируются
    (SC-07 — отдельное действие следующих PR).

    Создание: школа подставляется из профиля автора и не редактируется;
    если статус состояния не передан — первый по порядку из справочника.
    """

    serializer_class = PlantSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = Plant.objects.filter(archived_at__isnull=True).select_related(
            "school", "project", "species", "status", "phenophase", "responsible_user"
        )
        user = self.request.user
        if user.role == User.Role.ADMIN:
            return queryset
        return queryset.filter(school_id__in=user_school_ids(user))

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
        # Статус состояния по умолчанию — первый по порядку («Здоровое»).
        if serializer.validated_data.get("status") is None:
            default_status = Status.objects.order_by("order", "id").first()
            if default_status is None:
                raise ValidationError(
                    {"detail": "Справочник статусов пуст: выполните seed_plants_reference."}
                )
            extra["status"] = default_status
        serializer.save(**extra)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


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
