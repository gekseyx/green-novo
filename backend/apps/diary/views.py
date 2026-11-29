from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated

from .models import DiaryEntry
from .serializers import DiaryEntrySerializer


class DiaryEntryViewSet(viewsets.ModelViewSet):
    """
    CRUD записей дневника.

    TODO(команда 3): после появления plants.Plant добавить FK и вернуть
    пользовательское владение (get_queryset по plant__owner).
    """

    queryset = DiaryEntry.objects.all()
    serializer_class = DiaryEntrySerializer
    permission_classes = [IsAuthenticated]
