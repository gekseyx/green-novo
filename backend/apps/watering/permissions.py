"""Границы доступа к растениям для операций модуля полива."""

from django.db.models import Q, QuerySet

from apps.accounts.models import ClassMembership, SchoolMembership, User
from apps.plants.models import Plant


def _is_available(user) -> bool:
    return bool(
        user.is_authenticated
        and user.is_active
        and user.archived_at is None
    )


def _school_ids(user):
    """Возвращает школы по действующим привязкам, без неутверждённых учителей."""
    if not _is_available(user):
        return []
    if user.role == User.Role.TEACHER and user.is_approved and not user.is_rejected:
        return SchoolMembership.objects.filter(
            teacher__user=user,
            teacher__archived_at__isnull=True,
            school__archived_at__isnull=True,
            archived_at__isnull=True,
        ).values_list("school_id", flat=True)
    if user.role == User.Role.STUDENT:
        return ClassMembership.objects.filter(
            student__user=user,
            student__archived_at__isnull=True,
            school_class__archived_at__isnull=True,
            school_class__school__archived_at__isnull=True,
            archived_at__isnull=True,
        ).values_list("school_class__school_id", flat=True)
    return []


def visible_plants(user, queryset: QuerySet | None = None) -> QuerySet:
    """Действующие растения доступных школ; администратору доступно чтение всех школ."""
    if queryset is None:
        queryset = Plant.objects.all()
    queryset = queryset.filter(archived_at__isnull=True, school__archived_at__isnull=True)
    if not _is_available(user):
        return queryset.none()
    # Контракт паспортизации предоставляет администратору чтение всех школ.
    if user.role == User.Role.ADMIN:
        return queryset
    return queryset.filter(school_id__in=_school_ids(user))


def manageable_plants(user, queryset: QuerySet | None = None) -> QuerySet:
    """Расписания может менять только утверждённый учитель своей школы."""
    visible = visible_plants(user, queryset)
    if not _is_available(user) or user.role != User.Role.TEACHER:
        return visible.none()
    return visible


def waterable_plants(user, queryset: QuerySet | None = None) -> QuerySet:
    """Ученик поливает закреплённые за ним и никому не назначенные растения своей школы."""
    visible = visible_plants(user, queryset)
    if not _is_available(user):
        return visible.none()
    if user.role == User.Role.TEACHER:
        return visible
    if user.role == User.Role.STUDENT:
        return visible.filter(Q(responsible_user_id=user.pk) | Q(responsible_user__isnull=True))
    return visible.none()
