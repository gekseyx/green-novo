"""
Тесты импорта полевых данных школ из GeoJSON (команда import_school_geojson).

Фикстуры — маленькие inline-FeatureCollection с контрольными объектами,
не реальные выгрузки школ.
"""
import json
import shutil
import tempfile
import zipfile
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import School

from .management.commands.import_school_geojson import web_mercator_to_lonlat
from .models import Plant, PublicationStatus, Species, Status
from .tests import make_reference

# Контрольная точка реальной выгрузки гимназии №4 (EPSG:3857):
# территория школы в Новороссийске.
MERCATOR_X = 4200153.143655391
MERCATOR_Y = 5579397.686625481
EXPECTED_LAT = 44.731803
EXPECTED_LON = 37.730618


def feature(fid, x, y, **properties):
    base = {
        "_id": fid,
        "creationDate": "28.08.2026 11:20:00",
        "isDeleted": 0,
        "isDestroyed": 0,
    }
    base.update(properties)
    return {
        "type": "Feature",
        "id": fid,
        "geometry": {"type": "Point", "coordinates": [x, y]},
        "properties": base,
    }


def write_layer(folder, layer, features):
    path = Path(folder) / f"export_{layer}_2026-11-25-12-31-38.geojson"
    path.write_text(
        json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False),
        encoding="utf-8",
    )
    return path


class ImportCommandTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        # Статусы справочника (seed_plants_reference не вызываем — изолируем тесты).
        cls.healthy, cls.needs_care, cls.species, _ = make_reference()
        Status.objects.create(name="Требуется замена", color="#e53935", order=3)

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="geojson-import-")
        self.addCleanup(shutil.rmtree, self.folder, True)

    def run_import(self, school="Гимназия №4"):
        call_command("import_school_geojson", self.folder, school=school, verbosity=0)

    def tree_features(self):
        return [
            feature(101, MERCATOR_X, MERCATOR_Y, kind="Дуб пушистый", treeHeight=8.3,
                    stemDiameter="14", age="20-40 лет", ageLevel="Взрослое"),
            feature(102, MERCATOR_X + 10, MERCATOR_Y + 10, kind="Неизвестник редкостный",
                    plantDamages="Усыхание концевых побегов"),
            feature(103, MERCATOR_X + 20, MERCATOR_Y + 20, kind=None),
            feature(104, MERCATOR_X + 30, MERCATOR_Y + 30, kind="Дуб пушистый", isDestroyed=1),
        ]

    def test_web_mercator_control_point(self):
        """Конвертация EPSG:3857 → WGS84: контрольная точка гимназии №4 в Новороссийске."""
        lat, lon = web_mercator_to_lonlat(MERCATOR_X, MERCATOR_Y)
        self.assertAlmostEqual(lat, EXPECTED_LAT, places=5)
        self.assertAlmostEqual(lon, EXPECTED_LON, places=5)
        self.assertTrue(44.5 < lat < 44.9)
        self.assertTrue(37.5 < lon < 38.0)

    def test_import_creates_published_plants_with_attributes(self):
        write_layer(self.folder, "Tree", self.tree_features())
        self.run_import()

        school = School.objects.get(name="Гимназия №4")
        plants = Plant.objects.filter(school=school)
        # isDestroyed=1 объект пропущен — физически его нет на территории.
        self.assertEqual(plants.count(), 3)

        oak = plants.get(name="Дуб пушистый")
        self.assertEqual(oak.species, self.species)
        self.assertEqual(oak.status, self.healthy)
        self.assertEqual(oak.publication_status, PublicationStatus.PUBLISHED)
        self.assertTrue(oak.is_outdoor)
        self.assertAlmostEqual(oak.latitude, EXPECTED_LAT, places=5)
        self.assertAlmostEqual(oak.longitude, EXPECTED_LON, places=5)
        self.assertIn("Высота, м: 8.3", oak.place_description)
        self.assertIn("Диаметр ствола, см: 14", oak.place_description)
        self.assertIn("Возраст: 20-40 лет", oak.place_description)
        # Точной даты посадки в данных нет — фиксируем дату обследования.
        self.assertEqual(oak.planting_date.year, 2026)
        self.assertEqual(oak.planting_date.month, 8)

        damaged = plants.get(name="Неизвестник редкостный")
        self.assertEqual(damaged.status, self.needs_care)

        unnamed = plants.get(name="Дерево №103")
        self.assertIsNone(unnamed.species)

    def test_new_species_created_when_missing(self):
        write_layer(self.folder, "Tree", self.tree_features())
        self.run_import()

        species = Species.objects.get(name="Неизвестник редкостный")
        self.assertIn("импортирован из полевых данных", species.watering_note)
        self.assertIsNone(species.watering_interval_days)
        self.assertIsNone(species.watering_norm_ml)
        self.assertEqual(species.group_and_form, "Дерево")

    def test_idempotent_second_run_no_duplicates(self):
        write_layer(self.folder, "Tree", self.tree_features())
        self.run_import()
        counts = (Plant.objects.count(), Species.objects.count(), School.objects.count())

        self.run_import()
        self.assertEqual(
            (Plant.objects.count(), Species.objects.count(), School.objects.count()), counts
        )

    def test_archived_plant_not_resurrected(self):
        write_layer(self.folder, "Tree", self.tree_features())
        self.run_import()
        oak = Plant.objects.get(name="Дуб пушистый")
        oak.archive()

        self.run_import()
        oak.refresh_from_db()
        self.assertIsNotNone(oak.archived_at)
        # Дубликат поверх архивной карточки не создаётся.
        self.assertEqual(Plant.objects.filter(name="Дуб пушистый").count(), 1)

    def test_imported_points_on_public_map(self):
        write_layer(self.folder, "Tree", self.tree_features())
        self.run_import()

        response = self.client.get(reverse("plants-map"))
        self.assertEqual(response.status_code, 200)
        points = response.json()
        imported = [p for p in points if p["school"]["name"] == "Гимназия №4"]
        self.assertEqual(len(imported), 3)
        for point in imported:
            self.assertTrue(44.5 < point["latitude"] < 44.9)
            self.assertTrue(37.5 < point["longitude"] < 38.0)

    def test_zip_archive_input(self):
        write_layer(self.folder, "Tree", self.tree_features())
        zip_path = Path(self.folder) / "school.zip"
        with zipfile.ZipFile(zip_path, "w") as archive:
            for file in Path(self.folder).glob("*.geojson"):
                archive.write(file, arcname=f"export_2026-11-25/{file.name}")
        for file in Path(self.folder).glob("*.geojson"):
            file.unlink()

        call_command("import_school_geojson", str(zip_path), school="Гимназия №4", verbosity=0)
        self.assertEqual(Plant.objects.filter(school__name="Гимназия №4").count(), 3)

    def test_linestring_and_polygon_centers(self):
        """Неточечные слои (изгороди, цветники) импортируются по центру геометрии."""
        hedge = feature(201, 0, 0, kinds="Спирея Вангутта", **{"bushCount": 15})
        hedge["geometry"] = {
            "type": "LineString",
            "coordinates": [[MERCATOR_X, MERCATOR_Y], [MERCATOR_X + 20, MERCATOR_Y]],
        }
        flower = feature(202, 0, 0, kinds=None)
        flower["geometry"] = {
            "type": "Polygon",
            "coordinates": [[
                [MERCATOR_X, MERCATOR_Y + 50],
                [MERCATOR_X + 10, MERCATOR_Y + 50],
                [MERCATOR_X + 10, MERCATOR_Y + 60],
                [MERCATOR_X, MERCATOR_Y + 60],
                [MERCATOR_X, MERCATOR_Y + 50],
            ]],
        }
        write_layer(self.folder, "Hedge", [hedge])
        write_layer(self.folder, "Flower", [flower])
        self.run_import()

        hedge_plant = Plant.objects.get(name="Спирея Вангутта")
        self.assertIn("Кустов в изгороди: 15", hedge_plant.place_description)
        lat, lon = web_mercator_to_lonlat(MERCATOR_X + 10, MERCATOR_Y)
        self.assertAlmostEqual(hedge_plant.latitude, round(lat, 6), places=6)
        self.assertAlmostEqual(hedge_plant.longitude, round(lon, 6), places=6)

        self.assertTrue(Plant.objects.filter(name="Цветник №202").exists())

    def test_compound_kinds_first_species_full_in_description(self):
        features = self.tree_features() + [
            feature(105, MERCATOR_X + 40, MERCATOR_Y + 40,
                    kinds="Бирючина обыкновенная; Роза собачья"),
        ]
        write_layer(self.folder, "Tree", features)
        self.run_import()

        plant = Plant.objects.get(name="Бирючина обыкновенная")
        self.assertEqual(plant.species.name, "Бирючина обыкновенная")
        self.assertIn("Виды в посадке: Бирючина обыкновенная; Роза собачья",
                      plant.place_description)
