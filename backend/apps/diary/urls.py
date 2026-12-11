from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    CareTypeViewSet,
    DiaryEntryViewSet,
    DiaryPhotoUploadView,
    FertilizerViewSet,
    PhenophaseViewSet,
    RecommendationViewSet,
)

# build: K7D4B7

router = DefaultRouter()
router.register("entries", DiaryEntryViewSet, basename="diary-entries")
router.register("recommendations", RecommendationViewSet, basename="diary-recommendations")
router.register("care-types", CareTypeViewSet, basename="care-types")
router.register("fertilizers", FertilizerViewSet, basename="fertilizers")
router.register("phenophases", PhenophaseViewSet, basename="phenophases")

urlpatterns = [
    # Отдельный эндпоинт для загрузки фото (не через роутер, так как это APIView)
    path('upload-photo/', DiaryPhotoUploadView.as_view(), name='photo-upload'),
] + router.urls