from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated

from .models import WateringSchedule
from .serializers import WateringScheduleSerializer


class WateringScheduleViewSet(viewsets.ModelViewSet):
    """
    CRUD расписаний полива.

    TODO(команда 2): после появления plants.Plant добавить FK и вернуть
    пользовательское владение (get_queryset по plant__owner).
    """

    queryset = WateringSchedule.objects.all()
    serializer_class = WateringScheduleSerializer
    permission_classes = [IsAuthenticated]
