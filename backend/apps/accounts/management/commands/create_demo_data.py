from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.models import (
    ClassMembership,
    School,
    SchoolClass,
    SchoolMembership,
    StudentProfile,
    TeacherProfile,
    User,
)

DEMO_PASSWORD = "demo1234"


class Command(BaseCommand):
    help = (
        "Создаёт демо-данные платформы: администратора, школу, учителя, класс, "
        "ученика и учителя «на согласовании». Идемпотентно. Админ: A0001, "
        "ученик: S0001 (вход по коду), учитель: T0001 или teacher@demo.local "
        "(вход по username или email), все с паролем demo1234. T0002 — заявка "
        "на согласовании (вход закрыт до утверждения)."
    )

    def handle(self, *args, **options):
        admin, created = User.objects.get_or_create(
            username="A0001",
            defaults={
                "role": User.Role.ADMIN,
                "is_staff": True,
                "is_superuser": True,
            },
        )
        if created:
            admin.set_password(DEMO_PASSWORD)
        admin_flags_updated = False
        if not admin.is_staff:
            admin.is_staff = True
            admin_flags_updated = True
        if not admin.is_superuser:
            admin.is_superuser = True
            admin_flags_updated = True
        if created or admin_flags_updated:
            admin.save()

        teacher = User.objects.filter(username="T0001").first()
        if teacher is None:
            teacher = User.objects.create_user(
                username="T0001",
                password=DEMO_PASSWORD,
                email="teacher@demo.local",
                role=User.Role.TEACHER,
                first_name="Демо",
                last_name="Учитель",
            )
        teacher.email_verified_at = teacher.email_verified_at or timezone.now()
        teacher.approved_at = teacher.approved_at or timezone.now()
        teacher.save()

        school, _ = School.objects.get_or_create(name="Демо-школа")
        profile, _ = TeacherProfile.objects.get_or_create(user=teacher)
        SchoolMembership.objects.get_or_create(teacher=profile, school=school)
        if school.responsible_teacher_id is None:
            school.responsible_teacher = profile
            school.save(update_fields=["responsible_teacher"])

        school_class, _ = SchoolClass.objects.get_or_create(
            school=school, name="7А", defaults={"teacher": teacher}
        )

        student, created = User.objects.get_or_create(
            username="S0001",
            defaults={"role": User.Role.STUDENT},
        )
        if created:
            student.set_password(DEMO_PASSWORD)
            student.save()
        student_profile, _ = StudentProfile.objects.get_or_create(user=student)
        ClassMembership.objects.get_or_create(
            student=student_profile, school_class=school_class
        )

        # Заявка учителя «на согласовании»: видно в разделе «Преподаватели»,
        # вход закрыт до утверждения.
        pending, created = User.objects.get_or_create(
            username="T0002",
            defaults={
                "role": User.Role.TEACHER,
                "email": "newteacher@demo.local",
                "first_name": "Новый",
                "last_name": "Учитель",
            },
        )
        if created:
            pending.set_password(DEMO_PASSWORD)
            pending.save()
        pending_profile, _ = TeacherProfile.objects.get_or_create(user=pending)
        SchoolMembership.objects.get_or_create(teacher=pending_profile, school=school)

        self.stdout.write(self.style.SUCCESS("Демо-данные готовы."))
        self.stdout.write(self.style.SUCCESS(f"  Админ:   A0001 / {DEMO_PASSWORD}"))
        self.stdout.write(self.style.SUCCESS(f"  Ученик:  S0001 / {DEMO_PASSWORD} (класс 7А)"))
        self.stdout.write(
            self.style.SUCCESS(f"  Учитель: T0001 или teacher@demo.local / {DEMO_PASSWORD}")
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"  Заявка:  T0002 / {DEMO_PASSWORD} (на согласовании, вход закрыт)"
            )
        )
