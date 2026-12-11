import os
import uuid
from django.conf import settings
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from rest_framework.views import APIView
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework import viewsets, status, serializers
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied
from django.utils import timezone
from .models import DiaryEntry, Recommendation, CareType, Phenophase, Fertilizer
from .serializers import (
    DiaryEntrySerializer, DiaryEntryListSerializer,
    RecommendationSerializer, CareTypeSerializer, PhenophaseSerializer, FertilizerSerializer
)

# build: K7D4B7

class DiaryEntryViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        if self.action == 'list':
            return DiaryEntryListSerializer
        return DiaryEntrySerializer

    def get_queryset(self):
        user = self.request.user
        qs = DiaryEntry.objects.filter(archived_at__isnull=True)

        if user.role == 'student':
            qs = qs.filter(author_student=user)
        elif user.role == 'teacher':
            pass

        # Фильтры (SC-6)
        plant_id = self.request.query_params.get('plant')
        if plant_id:
            qs = qs.filter(plant_id=plant_id)

        entry_kind = self.request.query_params.get('entry_kind')
        if entry_kind:
            qs = qs.filter(entry_kind=entry_kind)

        has_problem = self.request.query_params.get('has_problem')
        if has_problem == 'true':
            qs = qs.filter(has_problem=True)

        return qs

    def perform_create(self, serializer):
        user = self.request.user
        if user.role != 'student':
            raise PermissionDenied("Только ученики могут создавать записи в дневнике наблюдений.")
        plant = serializer.validated_data.get('plant')
        if plant.responsible_user != user:
            raise PermissionDenied("Это растение не закреплено за вами.")
        if plant.archived_at is not None:
            raise PermissionDenied("Нельзя создавать записи по архивному растению.")
        if plant.status and plant.status.name == 'Требуется замена':
            raise PermissionDenied("Растение ожидает замены. Создание записей заблокировано.")
        serializer.save(author_student=user)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.archived_at = timezone.now()
        instance.save()
        return Response(status=status.HTTP_204_NO_CONTENT)


class DiaryPhotoUploadView(APIView):
    """
    Эндпоинт для реальной загрузки фото.
    """
    permission_classes = [IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser)

    def post(self, request, *args, **kwargs):
        file_obj = request.FILES.get('file')
        if not file_obj:
            return Response({"error": "Файл не передан"}, status=status.HTTP_400_BAD_REQUEST)

        ext = os.path.splitext(file_obj.name)[1]
        filename = f"{uuid.uuid4().hex}{ext}"
        file_path = os.path.join('diary', filename)

        saved_path = default_storage.save(file_path, ContentFile(file_obj.read()))
        file_url = f"{settings.MEDIA_URL}{saved_path}"

        return Response({
            "file_key": file_url,
            "preview_key": file_url
        }, status=status.HTTP_201_CREATED)


class RecommendationViewSet(viewsets.ModelViewSet):
    queryset = Recommendation.objects.all()
    serializer_class = RecommendationSerializer
    permission_classes = [IsAuthenticated]

    def perform_create(self, serializer):
        entry_id = self.request.data.get('entry')
        if not entry_id:
            raise serializers.ValidationError({"entry": "Поле entry обязательно"})
        entry = DiaryEntry.objects.get(id=entry_id)
        if self.request.user.role not in ['teacher', 'admin']:
            raise PermissionDenied("Только учителя могут оставлять рекомендации.")
        serializer.save(teacher=self.request.user, entry=entry, plant=entry.plant)


class CareTypeViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = CareType.objects.all()
    serializer_class = CareTypeSerializer
    permission_classes = [IsAuthenticated]


class FertilizerViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Fertilizer.objects.all()
    serializer_class = FertilizerSerializer
    permission_classes = [IsAuthenticated]


class PhenophaseViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Phenophase.objects.all()
    serializer_class = PhenophaseSerializer
    permission_classes = [IsAuthenticated]