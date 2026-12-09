from datetime import time

from django.core.management.base import BaseCommand

from apps.plants.models import Phenophase, Species, Status

STATUSES = [
    {"name": "Здоровое", "color": "#4caf50", "order": 1},
    {"name": "Нужен уход", "color": "#fdd835", "order": 2},
    {"name": "Требуется замена", "color": "#e53935", "order": 3},
]

PHENOPHASES = [
    {"name": "Всходы", "order": 1},
    {"name": "Рост", "order": 2},
    {"name": "Цветение", "order": 3},
    {"name": "Плодоношение", "order": 4},
    {"name": "Покой", "order": 5},
]

# Виды деревьев и кустарников, подходящие для зелёных проектов Новороссийска
# (сухое жаркое лето, ветреное побережье). Интервалы полива — базовая норма
# для модуля watering (SC-09), в днях.
MORNING = time(7, 0)

SPECIES = [
    {
        "name": "Дуб пушистый",
        "latin_name": "Quercus pubescens",
        "group_and_form": "Дерево, лиственное",
        "watering_interval_days": 14,
        "watering_time": MORNING,
        "watering_note": "Засухоустойчив; полив важен в первые 2–3 года после посадки.",
    },
    {
        "name": "Дуб скальный",
        "latin_name": "Quercus petraea",
        "group_and_form": "Дерево, лиственное",
        "watering_interval_days": 14,
        "watering_time": MORNING,
        "watering_note": "Засухоустойчив, ветроустойчив; подходит для склонов.",
    },
    {
        "name": "Граб восточный",
        "latin_name": "Carpinus orientalis",
        "group_and_form": "Дерево, лиственное",
        "watering_interval_days": 10,
        "watering_time": MORNING,
    },
    {
        "name": "Клён полевой",
        "latin_name": "Acer campestre",
        "group_and_form": "Дерево, лиственное",
        "watering_interval_days": 10,
        "watering_time": MORNING,
        "watering_note": "Хорошо переносит стрижку; подходит для живых изгородей.",
    },
    {
        "name": "Ясень обыкновенный",
        "latin_name": "Fraxinus excelsior",
        "group_and_form": "Дерево, лиственное",
        "watering_interval_days": 7,
        "watering_time": MORNING,
    },
    {
        "name": "Сосна крымская",
        "latin_name": "Pinus pallasiana",
        "group_and_form": "Дерево, хвойное",
        "watering_interval_days": 21,
        "watering_time": MORNING,
        "watering_note": "Очень засухоустойчива; избегать переувлажнения.",
    },
    {
        "name": "Кипарис вечнозелёный",
        "latin_name": "Cupressus sempervirens",
        "group_and_form": "Дерево, хвойное",
        "watering_interval_days": 14,
        "watering_time": MORNING,
    },
    {
        "name": "Тополь белый",
        "latin_name": "Populus alba",
        "group_and_form": "Дерево, лиственное",
        "watering_interval_days": 7,
        "watering_time": MORNING,
        "risks": "Агрессивная корневая система; обильная поросль. Пух самца-растения "
        "может вызывать аллергию.",
    },
    {
        "name": "Ива белая",
        "latin_name": "Salix alba",
        "group_and_form": "Дерево, лиственное",
        "watering_interval_days": 5,
        "watering_time": MORNING,
        "watering_note": "Влаголюбива; подходит для участков вблизи воды.",
    },
    {
        "name": "Шелковица белая",
        "latin_name": "Morus alba",
        "group_and_form": "Дерево, лиственное",
        "watering_interval_days": 10,
        "watering_time": MORNING,
        "safety": "Падение спелых плодов пачкает одежду и покрытия; плоды съедобны.",
    },
    {
        "name": "Акация белая (робиния)",
        "latin_name": "Robinia pseudoacacia",
        "group_and_form": "Дерево, лиственное",
        "watering_interval_days": 14,
        "watering_time": MORNING,
        "risks": "Инвазивный вид: активно распространяется корневой порослью и семенами, "
        "вытесняет местную флору.",
        "safety": "Кора и семена ядовиты; ветви хрупкие при сильном ветре.",
    },
    {
        "name": "Катальпа бигнониевидная",
        "latin_name": "Catalpa bignonioides",
        "group_and_form": "Дерево, лиственное",
        "watering_interval_days": 7,
        "watering_time": MORNING,
    },
    {
        "name": "Платан кленолистный",
        "latin_name": "Platanus × acerifolia",
        "group_and_form": "Дерево, лиственное",
        "watering_interval_days": 7,
        "watering_time": MORNING,
        "safety": "Плоды-шарики и ворсинки могут вызывать раздражение дыхательных путей.",
    },
    {
        "name": "Гледичия трёхколючковая",
        "latin_name": "Gleditsia triacanthos",
        "group_and_form": "Дерево, лиственное",
        "watering_interval_days": 10,
        "watering_time": MORNING,
        "safety": "Крупные ветвистые колючки на стволе — опасны для детей; "
        "рекомендуются бесшипные сорта.",
    },
    {
        "name": "Тюльпановое дерево",
        "latin_name": "Liriodendron tulipifera",
        "group_and_form": "Дерево, лиственное",
        "watering_interval_days": 7,
        "watering_time": MORNING,
        "watering_note": "Требует регулярного полива в жару; не переносит уплотнения почвы.",
    },
    {
        "name": "Сирень обыкновенная",
        "latin_name": "Syringa vulgaris",
        "group_and_form": "Кустарник",
        "watering_interval_days": 7,
        "watering_time": MORNING,
    },
    {
        "name": "Кизильник блестящий",
        "latin_name": "Cotoneaster lucidus",
        "group_and_form": "Кустарник",
        "watering_interval_days": 10,
        "watering_time": MORNING,
        "watering_note": "Засухоустойчив; хорошо переносит стрижку.",
    },
    {
        "name": "Спирея Вангутта",
        "latin_name": "Spiraea × vanhouttei",
        "group_and_form": "Кустарник",
        "watering_interval_days": 7,
        "watering_time": MORNING,
    },
    {
        "name": "Гибискус сирийский",
        "latin_name": "Hibiscus syriacus",
        "group_and_form": "Кустарник",
        "watering_interval_days": 7,
        "watering_time": MORNING,
    },
    {
        "name": "Бирючина обыкновенная",
        "latin_name": "Ligustrum vulgare",
        "group_and_form": "Кустарник",
        "watering_interval_days": 7,
        "watering_time": MORNING,
        "safety": "Плоды и листья ядовиты — недопустимо употребление детьми.",
    },
]


class Command(BaseCommand):
    help = (
        "Заполняет справочники паспортизации: статусы состояния (Здоровое, "
        "Нужен уход, Требуется замена), фенофазы (Всходы … Покой) и базовые "
        "виды деревьев/кустарников для Новороссийска с нормами полива. "
        "Идемпотентно: повторный запуск обновляет записи без дублей."
    )

    def handle(self, *args, **options):
        for data in STATUSES:
            Status.objects.update_or_create(name=data["name"], defaults=data)
        for data in PHENOPHASES:
            Phenophase.objects.update_or_create(name=data["name"], defaults=data)
        for data in SPECIES:
            Species.objects.update_or_create(
                name_key=data["name"].strip().casefold(), archived_at__isnull=True, defaults=data,
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Справочники готовы: статусов — {len(STATUSES)}, "
                f"фенофаз — {len(PHENOPHASES)}, видов — {len(SPECIES)}."
            )
        )
