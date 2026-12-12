"""
Импорт полевых данных школ (обследование зелёных насаждений) из GeoJSON-экспортов.

Источник данных — полевые обследования территорий школ (мобильное приложение
паспортизации, экспорт слоёв export_Tree/Bush/Hedge/Flower/VertGreen/TreeShrubArray).
Координаты в EPSG:3857 (Web Mercator, метры) — конвертируются в WGS84.

Почему сразу published: данные собраны самими школами в полевых обследованиях
и являются первичным фактом платформы, а не пользовательским контентом —
модерация карточек для них не требуется (решение для демо-витрины,
декабрь 2026). Фото в данных нет — импортируются только точки и атрибутика.

planting_date: точная дата посадки в данных отсутствует (plantYear всегда пуст,
возраст задан диапазонами вида «20-40 лет» — угадывать не допустимо). Поэтому
записывается дата полевого обследования (creationDate): растение заведомо
существовало на этот момент. Это documented-компромисс, а не выдуманная дата.

Уничтоженные/удалённые объекты (isDestroyed/isDeleted = 1) пропускаются:
физически их на территории нет, на карте они были бы фантомами.
"""
import json
import math
import re
import zipfile
from datetime import datetime
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import School
from apps.plants.models import Plant, PublicationStatus, Species, Status

WEB_MERCATOR_R = 6378137.0

# Округление координат для хранения и ключа дедупликации: 6 знаков ≈ 0,1 м —
# точнее полевого GPS всё равно нет, зато повторный импорт даёт те же значения.
COORD_DIGITS = 6

LAYER_NAMES = {
    "Tree": "Дерево",
    "Bush": "Кустарник",
    "Hedge": "Живая изгородь",
    "Flower": "Цветник",
    "VertGreen": "Вертикальное озеленение",
    "TreeShrubArray": "Древесно-кустарный массив",
}

LAYER_GROUPS = {
    "Tree": "Дерево",
    "Bush": "Кустарник",
    "Hedge": "Кустарник, живая изгородь",
    "Flower": "Цветы",
    "VertGreen": "Лианы, вертикальное озеленение",
    "TreeShrubArray": "Древесно-кустарный массив",
}

# Не пустые значения атрибутики попадают в описание места карточки.
# Порядок списка = порядок в тексте описания.
DESCRIPTION_FIELDS = [
    ("plantType", "Тип посадки"),
    ("treeHeight", "Высота, м"),
    ("bushHeight", "Высота, м"),
    ("height", "Высота, м"),
    ("vertGreenHeight", "Высота, м"),
    ("stemDiameter", "Диаметр ствола, см"),
    ("crownDiameter", "Диаметр кроны, м"),
    ("trunkHeight", "Высота ствола, м"),
    ("stemCount", "Число стволов"),
    ("age", "Возраст"),
    ("ageLevel", "Возрастное состояние"),
    ("tier", "Ярус"),
    ("bushCount", "Кустов в изгороди"),
    ("plantCount", "Число растений"),
    ("length", "Длина, м"),
    ("width", "Ширина, м"),
    ("flowerArea", "Площадь, м²"),
    ("arrayArea", "Площадь массива, м²"),
    ("stateCategory", "Состояние при обследовании"),
    ("plantDamages", "Повреждения"),
    ("growthFeatures", "Особенности роста"),
    ("comment", "Комментарий обследования"),
]

STATUS_HEALTHY = "Здоровое"
STATUS_NEEDS_CARE = "Нужен уход"
STATUS_REPLACE = "Требуется замена"

# Категории состояния из полевых обследований → статус карточки.
# «Сухостой» — мертвое дерево: «Здоровое» ему ставить нельзя, оно кандидат на замену.
STATE_TO_STATUS = {
    "сухостой": STATUS_REPLACE,
    "усыхающие": STATUS_NEEDS_CARE,
    "сильно ослабленные": STATUS_NEEDS_CARE,
    "ослабленные": STATUS_NEEDS_CARE,
}

LAYER_FILE_RE = re.compile(r"^export_([A-Za-z]+)_\d{4}-\d{2}-\d{2}.*\.geojson$")


def web_mercator_to_lonlat(x, y):
    """EPSG:3857 (метры) → (широта, долгота) WGS84. Стандартная инверсия Меркатора."""
    lon = math.degrees(x / WEB_MERCATOR_R)
    lat = math.degrees(2.0 * math.atan(math.exp(y / WEB_MERCATOR_R)) - math.pi / 2.0)
    return lat, lon


def geometry_center(geometry):
    """
    Единая точка объекта в EPSG:3857: Point — как есть, LineString — середина
    вершин, Polygon — центроид внешнего кольца (без замыкающей вершины).
    """
    if not geometry:
        return None
    gtype = geometry.get("type")
    coords = geometry.get("coordinates")
    if gtype == "Point" and coords:
        return coords[0], coords[1]
    if gtype == "LineString" and coords:
        xs = [c[0] for c in coords]
        ys = [c[1] for c in coords]
        return sum(xs) / len(xs), sum(ys) / len(ys)
    if gtype == "Polygon" and coords and coords[0]:
        ring = coords[0]
        if len(ring) > 1 and ring[0] == ring[-1]:
            ring = ring[:-1]
        xs = [c[0] for c in ring]
        ys = [c[1] for c in ring]
        return sum(xs) / len(xs), sum(ys) / len(ys)
    return None


def normalize_species_key(name):
    """Ключ сопоставления вида: регистронезависимо, ё≈е (разночтения в полевых данных)."""
    return name.strip().casefold().replace("ё", "е")


def parse_creation_date(raw):
    """Дата обследования вида «28.08.2026 11:20:00» → aware datetime или None."""
    if not raw:
        return None
    for fmt in ("%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M", "%d.%m.%Y"):
        try:
            return timezone.make_aware(datetime.strptime(raw.strip(), fmt))
        except ValueError:
            continue
    return None


def layer_from_filename(filename):
    match = LAYER_FILE_RE.match(Path(filename).name)
    if match:
        return match.group(1)
    return None


def collect_geojson_sources(path):
    """
    Источники geojson: папка (рекурсивно) или zip-архив (читается в память).
    Возвращает список (слой, имя_файла, распарсенный FeatureCollection).
    """
    sources = []
    path = Path(path)
    entries = []  # (filename, bytes)

    if path.is_file() and zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            for info in archive.namelist():
                if info.endswith(".geojson") and "__MACOSX" not in info:
                    entries.append((Path(info).name, archive.read(info)))
    elif path.is_dir():
        for file in sorted(path.rglob("*.geojson")):
            if "__MACOSX" not in file.parts:
                entries.append((file.name, file.read_bytes()))
    else:
        raise CommandError(f"Путь не найден или не является папкой/zip: {path}")

    if not entries:
        raise CommandError(f"В {path} не найдено ни одного .geojson файла.")

    for filename, raw in entries:
        layer = layer_from_filename(filename)
        if layer is None:
            # Слой не распознан по имени — пропускаем с записью в отчёт.
            sources.append((None, filename, None))
            continue
        data = json.loads(raw.decode("utf-8"))
        sources.append((layer, filename, data))
    return sources


def extract_species_name(properties):
    """Вид из полей kind (деревья) / kinds (кусты, изгороди). Составные — первый вид."""
    raw = properties.get("kind") or properties.get("kinds")
    if not raw or not str(raw).strip():
        return None, None
    raw = str(raw).strip()
    first = raw.split(";")[0].strip()
    return first, raw


def build_description(properties, layer, full_kinds):
    """Описание места из непустых атрибутов обследования."""
    parts = []
    if full_kinds and ";" in full_kinds:
        parts.append(f"Виды в посадке: {full_kinds}")
    for field, label in DESCRIPTION_FIELDS:
        value = properties.get(field)
        if value is None:
            continue
        if isinstance(value, str):
            value = value.strip()
            if not value:
                continue
        parts.append(f"{label}: {value}")
    header = LAYER_NAMES.get(layer, layer)
    if not parts:
        return f"{header}. Импортировано из полевых данных школы, атрибутика не заполнена."
    return f"{header}. " + ". ".join(parts) + "."


def resolve_status_name(properties):
    """Статус состояния карточки по повреждениям и категории состояния."""
    damages = properties.get("plantDamages")
    if damages and str(damages).strip():
        return STATUS_NEEDS_CARE
    state = properties.get("stateCategory")
    if state and str(state).strip():
        mapped = STATE_TO_STATUS.get(str(state).strip().casefold())
        if mapped:
            return mapped
    return STATUS_HEALTHY


def build_plant_name(species_name, layer, feature_id):
    """Название карточки: вид, если известен, иначе типовое с номером объекта обследования."""
    if species_name:
        return species_name
    base = LAYER_NAMES.get(layer, "Растение")
    return f"{base} №{feature_id}"


class Command(BaseCommand):
    help = (
        "Импорт полевых данных школы из GeoJSON-экспортов (слои Tree/Bush/Hedge/"
        "Flower/VertGreen/TreeShrubArray, EPSG:3857) в карточки растений. "
        "Карточки создаются сразу опубликованными: это первичные полевые данные "
        "школ, а не пользовательский контент. Идемпотентно: ключ дедупликации — "
        "школа + координаты (6 знаков) + название; повторный прогон обновляет "
        "карточки без дублей. Заархивированные карточки не трогаем. "
        "Требует заполненного справочника статусов (seed_plants_reference)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "path",
            help="Папка с .geojson-файлами экспорта или zip-архив выгрузки.",
        )
        parser.add_argument(
            "--school",
            required=True,
            help='Название школы, например "Гимназия №4". Существующая школа ищется '
            "точно по имени, затем по вхождению подстроки; иначе создаётся новая.",
        )

    def handle(self, *args, **options):
        statuses = {
            name: Status.objects.filter(name=name).first()
            for name in (STATUS_HEALTHY, STATUS_NEEDS_CARE, STATUS_REPLACE)
        }
        missing = [name for name, obj in statuses.items() if obj is None]
        if missing:
            raise CommandError(
                f"В справочнике нет статусов: {', '.join(missing)}. "
                "Сначала выполните: python manage.py seed_plants_reference"
            )

        school = self.resolve_school(options["school"])
        self.stdout.write(f"Школа: {school.name} (id={school.pk})")

        sources = collect_geojson_sources(options["path"])
        species_cache = {}
        created_species = []
        stats = {}  # layer -> [imported, skipped]
        total_created = total_updated = total_skipped = 0

        with transaction.atomic():
            for layer, filename, data in sources:
                if layer is None:
                    self.stdout.write(
                        self.style.WARNING(f"Пропущен файл (слой не распознан): {filename}")
                    )
                    continue
                layer_stats = stats.setdefault(layer, [0, 0])
                for feature in data.get("features", []):
                    result = self.import_feature(
                        feature, layer, school, statuses, species_cache, created_species
                    )
                    if result == "skipped":
                        layer_stats[1] += 1
                        total_skipped += 1
                    else:
                        layer_stats[0] += 1
                        if result == "created":
                            total_created += 1
                        else:
                            total_updated += 1

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS(f"Импорт завершён для «{school.name}»."))
        for layer in sorted(stats):
            imported, skipped = stats[layer]
            self.stdout.write(f"  {layer}: импортировано {imported}, пропущено {skipped}")
        self.stdout.write(
            f"Создано: {total_created}, обновлено: {total_updated}, пропущено: {total_skipped}."
        )
        if created_species:
            self.stdout.write(f"Новых видов в справочнике: {len(created_species)}:")
            for name in sorted(created_species):
                self.stdout.write(f"  + {name}")

    def resolve_school(self, name):
        school = School.objects.filter(name=name).first()
        if school:
            return school
        matches = list(School.objects.filter(name__icontains=name))
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise CommandError(
                f"По подстроке «{name}» найдено несколько школ — уточните название: "
                + ", ".join(s.name for s in matches)
            )
        school, _ = School.objects.get_or_create(name=name)
        self.stdout.write(f"Создана школа «{name}».")
        return school

    def resolve_species(self, species_name, layer, cache, created_species):
        """Вид из справочника: точное совпадение, затем ё≈е; иначе — создание."""
        if not species_name:
            return None
        exact_key = species_name.strip().casefold()
        if exact_key in cache:
            return cache[exact_key]

        species = Species.objects.filter(
            name_key=exact_key, archived_at__isnull=True
        ).first()
        if species is None:
            normalized = normalize_species_key(species_name)
            candidates = [
                obj
                for obj in Species.objects.filter(archived_at__isnull=True)
                if normalize_species_key(obj.name) == normalized
            ]
            species = candidates[0] if candidates else None

        if species is None:
            species = Species.objects.create(
                name=species_name.strip(),
                group_and_form=LAYER_GROUPS.get(layer, ""),
                watering_note="Вид импортирован из полевых данных школ — нормы полива не заданы.",
            )
            created_species.append(species.name)
            self.stdout.write(f"  Создан вид: {species.name} (слой {layer})")
        else:
            self.stdout.write(f"  Вид сопоставлен со справочником: {species.name}")
        cache[exact_key] = species
        return species

    def import_feature(self, feature, layer, school, statuses, species_cache, created_species):
        properties = feature.get("properties") or {}
        feature_id = properties.get("_id") or feature.get("id") or "?"

        if properties.get("isDeleted") or properties.get("isDestroyed"):
            return "skipped"

        center = geometry_center(feature.get("geometry"))
        if center is None:
            self.stdout.write(
                self.style.WARNING(f"  Пропуск #{feature_id} ({layer}): нет координат.")
            )
            return "skipped"
        lat, lon = web_mercator_to_lonlat(*center)
        if not (43.0 < lat < 46.5 and 35.0 < lon < 40.5):
            self.stdout.write(
                self.style.WARNING(
                    f"  Внимание: объект #{feature_id} ({layer}) вне ожидаемого региона "
                    f"Новороссийска: {lat:.5f}, {lon:.5f} — импортируем как есть."
                )
            )
        lat = round(lat, COORD_DIGITS)
        lon = round(lon, COORD_DIGITS)

        species_name, full_kinds = extract_species_name(properties)
        species = self.resolve_species(species_name, layer, species_cache, created_species)

        name = build_plant_name(species_name, layer, feature_id)
        planting_date = parse_creation_date(properties.get("creationDate")) or timezone.now()
        status_name = resolve_status_name(properties)

        defaults = {
            "species": species,
            "status": statuses[status_name],
            "place_description": build_description(properties, layer, full_kinds),
            "planting_date": planting_date,
            "is_outdoor": True,
            "publication_status": PublicationStatus.PUBLISHED,
        }
        lookup = {
            "school": school,
            "latitude": lat,
            "longitude": lon,
            "name": name,
        }
        existing = Plant.objects.filter(**lookup).first()
        if existing is not None and existing.archived_at is not None:
            self.stdout.write(
                self.style.WARNING(
                    f"  Пропуск #{feature_id} ({layer}): карточка в архиве, не трогаем."
                )
            )
            return "skipped"

        _, created = Plant.objects.update_or_create(**lookup, defaults=defaults)
        return "created" if created else "updated"
