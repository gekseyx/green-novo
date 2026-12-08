from django.contrib import admin

from .models import (
    HistoryEntry,
    Phenophase,
    Photo,
    Plant,
    Project,
    Request,
    Species,
    Status,
)


@admin.register(Species)
class SpeciesAdmin(admin.ModelAdmin):
    list_display = ("name", "latin_name", "watering_interval_days", "group_and_form")
    search_fields = ("name", "latin_name")


@admin.register(Status)
class StatusAdmin(admin.ModelAdmin):
    list_display = ("name", "color", "order")
    ordering = ("order",)


@admin.register(Phenophase)
class PhenophaseAdmin(admin.ModelAdmin):
    list_display = ("name", "order")
    ordering = ("order",)


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("name", "school", "status", "publication_status")
    list_filter = ("status", "publication_status")
    search_fields = ("name",)


@admin.register(Plant)
class PlantAdmin(admin.ModelAdmin):
    list_display = ("name", "school", "species", "status", "publication_status")
    list_filter = ("publication_status", "status")
    search_fields = ("name",)
    raw_id_fields = ["project", "species", "status", "phenophase", "school"]


@admin.register(Photo)
class PhotoAdmin(admin.ModelAdmin):
    list_display = ("id", "plant", "project", "has_children", "consent", "author")
    raw_id_fields = ["plant", "project", "author"]


@admin.register(Request)
class RequestAdmin(admin.ModelAdmin):
    list_display = ("id", "type", "school", "plant", "author", "curator", "status")
    list_filter = ("type", "status")
    raw_id_fields = ["school", "plant", "new_plant", "author", "curator"]


@admin.register(HistoryEntry)
class HistoryEntryAdmin(admin.ModelAdmin):
    list_display = ("object_type", "object_id", "field", "user", "created_at")
    list_filter = ("object_type",)
    raw_id_fields = ["user"]
