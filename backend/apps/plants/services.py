from datetime import time

from django.db.models.functions import Coalesce

from .models import HistoryEntry, Photo

DEFAULT_WATERING_TIME = time(7, 0)
# Типовые профили внутри диапазонов справочника seed_plants_reference.
# Они используются только для новых видов, созданных через заявку, и не меняют
# уже заполненные агрономические нормы справочника.
_TREE_WATERING_DEFAULT = (10, 12000)
_CONIFER_WATERING_DEFAULT = (14, 10000)
_SHRUB_WATERING_DEFAULT = (7, 4000)


def watering_defaults_for_species(group_and_form, interval_days=None, norm_ml=None):
    """Вернуть норму нового вида, дополнив явные значения дефолтом по группе.

    Диапазоны в seed: деревья 10–20 л, кустарники 3–4,5 л. Если группа не
    указана, применяется древесный профиль: школьные зелёные проекты и импорт
    полевых данных состоят преимущественно из деревьев.
    """
    normalized = (group_and_form or "").strip().casefold()
    if "кустарник" in normalized or "изгород" in normalized:
        default_interval, default_norm = _SHRUB_WATERING_DEFAULT
    elif "хвой" in normalized:
        default_interval, default_norm = _CONIFER_WATERING_DEFAULT
    else:
        default_interval, default_norm = _TREE_WATERING_DEFAULT
    return {
        "watering_interval_days": (
            interval_days if interval_days is not None else default_interval
        ),
        "watering_norm_ml": norm_ml if norm_ml is not None else default_norm,
        "watering_time": DEFAULT_WATERING_TIME,
    }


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
