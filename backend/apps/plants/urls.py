from rest_framework.routers import DefaultRouter

from .views import (
    PhenophaseViewSet,
    PhotoViewSet,
    PlantViewSet,
    RequestViewSet,
    SpeciesViewSet,
    StatusViewSet,
)

# Префикс /api/v1/plants/ задан в config/urls.py — здесь регистрируем без него.
# Справочники регистрируются до карточек (пустой префикс): иначе «species»
# и др. сопоставлялись бы с {pk} карточки.
router = DefaultRouter()
router.register("species", SpeciesViewSet, basename="plant-species")
router.register("statuses", StatusViewSet, basename="plant-statuses")
router.register("phenophases", PhenophaseViewSet, basename="plant-phenophases")
router.register("requests", RequestViewSet, basename="plant-requests")
router.register("photos", PhotoViewSet, basename="plant-photos")
router.register("", PlantViewSet, basename="plants")

urlpatterns = router.urls
