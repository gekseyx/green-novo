from datetime import timedelta

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.plants.models import Plant

from .models import WateringLog, WateringSchedule, WeatherForecastDay
from .permissions import manageable_plants, visible_plants, waterable_plants
from .serializers import (
    ScheduleCreateSerializer,
    WateringCancelSerializer,
    WateringLogSerializer,
    WateringScheduleSerializer,
)
from .services import cancel_last_watering, mark_watered
from .weather_store import DEFAULT_LOCATION, DEFAULT_TIMEZONE, MAX_AGE


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def stored_weather(request):
    """Прогноз для экрана полива; внешние запросы здесь не выполняются."""
    days = WeatherForecastDay.objects.filter(
        latitude=DEFAULT_LOCATION[0], longitude=DEFAULT_LOCATION[1],
        timezone_name=DEFAULT_TIMEZONE, fetched_at__gte=timezone.now() - MAX_AGE,
    ).order_by("date")
    return Response([{
        "date": day.date, "code": day.code, "minTemperature": day.temperature_min,
        "maxTemperature": day.temperature_max, "precipitation": day.precipitation_mm,
        "fetchedAt": day.fetched_at,
    } for day in days])


def _new_schedule(
    plant, user, interval_days, preferred_watering_time=None, notes="", norm_source=None,
    water_amount_ml=None,
):
    """Создание под блокировкой растения; защита от дублей продублирована в БД."""
    with transaction.atomic():
        plant = Plant.objects.select_for_update().get(pk=plant.pk)
        if plant.archived_at is not None:
            raise ValidationError({"detail": "Растение находится в архиве."})
        if WateringSchedule.objects.filter(plant=plant, archived_at__isnull=True).exists():
            raise ValidationError({"detail": "Для растения уже есть активное расписание."})
        last_log = WateringLog.objects.filter(
            Q(plant=plant) | Q(plant__isnull=True, schedule__plant=plant),
            archived_at__isnull=True, cancelled_at__isnull=True,
        ).order_by("-watered_at", "-pk").first()
        last_at = last_log.watered_at if last_log else None
        base_date = timezone.localdate(last_at) if last_at else timezone.localdate()
        return WateringSchedule.objects.create(
            plant=plant, owner=user, norm_source=norm_source, interval_days=interval_days,
            water_amount_ml=water_amount_ml,
            preferred_watering_time=preferred_watering_time, notes=notes, last_watered_at=last_at,
            next_watering_date=base_date + timedelta(days=interval_days),
        )


class WateringScheduleViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin,
                              mixins.CreateModelMixin, mixins.UpdateModelMixin,
                              viewsets.GenericViewSet):
    """Активные расписания своей школы; редактирование доступно учителю."""

    serializer_class = WateringScheduleSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return WateringSchedule.objects.filter(
            plant__in=visible_plants(self.request.user), archived_at__isnull=True
        ).select_related("plant", "norm_source", "owner")

    def create(self, request, *args, **kwargs):
        data = ScheduleCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        plant = get_object_or_404(visible_plants(request.user), pk=data.validated_data["plant"])
        if not manageable_plants(request.user).filter(pk=plant.pk).exists():
            raise PermissionDenied("Создавать расписание вручную может только учитель.")
        try:
            schedule = _new_schedule(plant, request.user, **{
                key: value for key, value in data.validated_data.items() if key != "plant"
            })
        except IntegrityError:
            raise ValidationError({"detail": "Для растения уже есть активное расписание."})
        return Response(self.get_serializer(schedule).data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        schedule = self.get_object()
        if not manageable_plants(request.user).filter(pk=schedule.plant_id).exists():
            raise PermissionDenied("Редактировать расписание может только учитель.")
        if "plant" in request.data:
            raise ValidationError({"plant": "Нельзя изменить растение в расписании."})
        serializer = self.get_serializer(
            schedule, data=request.data, partial=kwargs.pop("partial", False)
        )
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            Plant.objects.select_for_update().get(pk=schedule.plant_id)
            schedule = WateringSchedule.objects.select_for_update().get(pk=schedule.pk)
            if schedule.archived_at is not None:
                raise ValidationError({"detail": "Расписание находится в архиве."})
            interval = serializer.validated_data.get("interval_days", schedule.interval_days)
            serializer.instance = schedule
            updates = {}
            if "interval_days" in serializer.validated_data and interval != schedule.interval_days:
                base_date = (
                    timezone.localdate(schedule.last_watered_at)
                    if schedule.last_watered_at else timezone.localdate()
                )
                updates["next_watering_date"] = base_date + timedelta(days=interval)
                updates["norm_source"] = None
            serializer.save(**updates)
        return Response(serializer.data)


class WateringLogViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Чтение журнала по растению, без доступа к архивным расписаниям."""

    serializer_class = WateringLogSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = WateringLog.objects.filter(
            Q(plant__in=visible_plants(self.request.user)) |
            Q(plant__isnull=True, schedule__plant__in=visible_plants(self.request.user)),
            schedule__archived_at__isnull=True, archived_at__isnull=True,
        ).select_related("schedule", "watered_by")
        plant_id = self.request.query_params.get("plant")
        if plant_id is not None:
            if not plant_id.isdecimal() or int(plant_id) < 1:
                raise ValidationError({"plant": "Укажите корректный идентификатор растения."})
            get_object_or_404(visible_plants(self.request.user), pk=int(plant_id))
            queryset = queryset.filter(
                Q(plant_id=int(plant_id)) |
                Q(plant__isnull=True, schedule__plant_id=int(plant_id))
            )
        return queryset


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def water_plant(request, plant_id):
    """Отметка полива и при необходимости создание расписания по норме вида."""
    plant = get_object_or_404(waterable_plants(request.user), pk=plant_id)
    try:
        log = mark_watered(plant, request.user)
    except DjangoValidationError as exc:
        raise ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages)
    except IntegrityError:
        raise ValidationError({"detail": "Расписание уже создано. Повторите запрос."})
    return Response(WateringLogSerializer(log).data, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def cancel_watering(request, plant_id):
    """Учитель своей школы отменяет конкретный последний полив с причиной."""
    plant = get_object_or_404(manageable_plants(request.user), pk=plant_id)
    data = WateringCancelSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    try:
        log = cancel_last_watering(plant, request.user, **data.validated_data)
    except DjangoValidationError as exc:
        raise ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages)
    return Response(WateringLogSerializer(log).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def assign_schedule(request, plant_id):
    """Назначение готовой нормы без изменения её параметров."""
    if request.data:
        raise ValidationError({"detail": "Параметры нормы изменять нельзя."})
    plant = get_object_or_404(waterable_plants(request.user).select_related("species"), pk=plant_id)
    species = plant.species
    if species is None or not species.watering_interval_days:
        raise ValidationError({"detail": "Для растения не указана норма полива."})
    try:
        schedule = _new_schedule(
            plant, request.user, species.watering_interval_days,
            preferred_watering_time=species.watering_time, norm_source=species,
            water_amount_ml=species.watering_norm_ml,
        )
    except IntegrityError:
        raise ValidationError({"detail": "Для растения уже есть активное расписание."})
    return Response(WateringScheduleSerializer(schedule).data, status=status.HTTP_201_CREATED)
