from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.core.exceptions import ValidationError

from .models import (
    ClassMembership,
    School,
    SchoolClass,
    SchoolMembership,
    StudentProfile,
    TeacherProfile,
    User,
)


def _apply_moderation(modeladmin, request, queryset, action, label: str) -> None:
    skipped = []
    for user in queryset:
        try:
            action(user)
        except ValidationError as exc:
            skipped.append(f"{user.username}: {'; '.join(exc.messages)}")
    if skipped:
        modeladmin.message_user(
            request, f"Не {label}: " + "; ".join(skipped), level=messages.WARNING
        )


@admin.action(description="Утвердить учётные записи (модерация учителей)")
def approve_users(modeladmin, request, queryset):
    _apply_moderation(
        modeladmin, request, queryset, lambda user: user.approve(request.user), "утверждены"
    )


@admin.action(description="Отклонить учётные записи (модерация учителей)")
def reject_users(modeladmin, request, queryset):
    _apply_moderation(
        modeladmin, request, queryset, lambda user: user.reject(request.user), "отклонены"
    )


@admin.register(User)
class PlatformUserAdmin(UserAdmin):
    list_display = (
        "username", "email", "role", "email_verified_at", "moderation_status", "approved_at",
    )
    list_filter = UserAdmin.list_filter + ("role",)
    search_fields = ("username", "email")
    raw_id_fields = ["approved_by", "rejected_by"]
    actions = [approve_users, reject_users]
    fieldsets = UserAdmin.fieldsets + (
        (
            "Роль и модерация",
            {
                "fields": (
                    "role",
                    "email_verified_at",
                    "approved_at",
                    "approved_by",
                    "rejected_at",
                    "rejected_by",
                    "rejection_reason",
                    "archived_at",
                )
            },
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
    list_display = ("name", "school", "teacher", "invite_uuid", "created_at")
    list_filter = ["school"]
    search_fields = ["name", "teacher__username"]
    raw_id_fields = ["teacher"]


@admin.register(TeacherProfile)
class TeacherProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "created_at")
    search_fields = ["user__username"]


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "created_at")
    search_fields = ["user__username"]


@admin.register(SchoolMembership)
class SchoolMembershipAdmin(admin.ModelAdmin):
    list_display = ("teacher", "school", "created_at", "archived_at")
    list_filter = ["school"]
    search_fields = ["teacher__user__username"]
    raw_id_fields = ["teacher"]


@admin.register(ClassMembership)
class ClassMembershipAdmin(admin.ModelAdmin):
    list_display = ("student", "school_class", "created_at", "archived_at")
    list_filter = ["school_class__school"]
    search_fields = ["student__user__username"]
    raw_id_fields = ["student", "school_class"]
