from django.db import migrations, models


def populate_name_keys(apps, schema_editor):
    Species = apps.get_model("plants", "Species")
    active = {}
    queryset = Species.objects.using(schema_editor.connection.alias)
    for species in queryset.order_by("pk").iterator():
        key = species.name.strip().casefold()
        if species.archived_at is None:
            if key in active:
                raise RuntimeError(
                    f"Дубли активных видов: {active[key]} и {species.pk}. "
                    "Согласуйте исправление данных перед миграцией."
                )
            active[key] = species.pk
        queryset.filter(pk=species.pk).update(name_key=key)


class Migration(migrations.Migration):
    dependencies = [
        ("plants", "0003_one_pending_replacement"),
    ]

    operations = [
        migrations.AddField(
            model_name="species",
            name="name_key",
            field=models.CharField(blank=True, editable=False, max_length=600),
        ),
        migrations.RunPython(populate_name_keys, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="species",
            constraint=models.UniqueConstraint(
                condition=models.Q(archived_at__isnull=True),
                fields=("name_key",),
                name="plants_active_species_name_key",
            ),
        ),
    ]
