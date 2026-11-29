from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.core.exceptions import ValidationError

from .models import School, SchoolClass, StudentProfile, TeacherProfile, User


@admin.action(description="Подтвердить учётные записи (модерация учителей)")
def approve_users(modeladmin, request, queryset):
    rejected = []
    for user in queryset:
        try:
            user.approve(request.user)
        except ValidationError as exc:
            rejected.append(f"{user.username}: {'; '.join(exc.messages)}")
    if rejected:
        modeladmin.message_user(
            request, "Не подтверждены: " + "; ".join(rejected), level=messages.WARNING
        )


@admin.register(User)
class PlatformUserAdmin(UserAdmin):
    list_display = ("username", "email", "role", "email_verified_at", "approved_at")
    list_filter = UserAdmin.list_filter + ("role",)
    search_fields = ("username", "email")
    raw_id_fields = ["approved_by"]
    actions = [approve_users]
    fieldsets = UserAdmin.fieldsets + (
        (
            "Роль и подтверждение",
            {"fields": ("role", "email_verified_at", "approved_at", "approved_by", "archived_at")},
        ),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Роль и подтверждение", {"fields": ("role", "email")}),
    )


@admin.register(School)
class SchoolAdmin(admin.ModelAdmin):
    list_display = ("name", "responsible_teacher", "created_at")
    search_fields = ("name", "responsible_teacher__user__username")
    raw_id_fields = ["responsible_teacher"]


@admin.register(SchoolClass)
class SchoolClassAdmin(admin.ModelAdmin):
    list_display = ("name", "school", "teacher", "created_at")
    list_filter = ["school"]
    search_fields = ["name", "teacher__username"]
    raw_id_fields = ["teacher"]


@admin.register(TeacherProfile)
class TeacherProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "school", "created_at")
    list_filter = ["school"]
    search_fields = ["user__username"]


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "school", "school_class", "created_at")
    list_filter = ["school"]
    search_fields = ["user__username"]
