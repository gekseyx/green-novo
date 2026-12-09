from django.db.models.functions import Coalesce

from .models import HistoryEntry, Photo


def active_photos():
    return Photo.objects.filter(archived_at__isnull=True).exclude(
        has_children=True, consent=False,
    ).order_by(Coalesce("taken_at", "created_at").desc(), "-pk")


HISTORY_FIELDS = (
    "name", "species", "status", "phenophase", "latitude", "longitude",
    "publication_status", "archived_at",
)


def plant_history_values(plant):
    values = {}
    for field in HISTORY_FIELDS:
        value = getattr(plant, plant._meta.get_field(field).attname)
        values[field] = "" if value is None else str(value)
    return values


def record_plant_changes(plant, before, user):
    for field, value in plant_history_values(plant).items():
        if before[field] != value:
            HistoryEntry.objects.create(
                object_type=HistoryEntry.ObjectType.PLANT,
                object_id=plant.pk,
                field=field,
                old_value=before[field],
                new_value=value,
                user=user,
            )
