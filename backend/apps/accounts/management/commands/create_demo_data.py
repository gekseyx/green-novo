from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.models import School, SchoolClass, StudentProfile, TeacherProfile, User

DEMO_PASSWORD = "demo1234"


class Command(BaseCommand):
    help = (
        "Создаёт демо-данные платформы: администратора, школу, ответственного "
        "учителя, класс и ученика. Идемпотентно. Админ: A0001/demo1234, "
        "ученик: S0001/demo1234 (вход по коду), учитель: T0001 или "
        "teacher@demo.local / demo1234 (вход по username или email)."
    )

    def handle(self, *args, **options):
        admin, created = User.objects.get_or_create(
            username="A0001",
            defaults={"role": User.Role.ADMIN},
        )
        if created:
            admin.set_password(DEMO_PASSWORD)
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
        profile, _ = TeacherProfile.objects.get_or_create(user=teacher, defaults={"school": school})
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
        StudentProfile.objects.get_or_create(
            user=student, defaults={"school": school, "school_class": school_class}
        )

        self.stdout.write(self.style.SUCCESS("Демо-данные готовы."))
        self.stdout.write(self.style.SUCCESS(f"  Админ:   A0001 / {DEMO_PASSWORD}"))
        self.stdout.write(self.style.SUCCESS(f"  Ученик:  S0001 / {DEMO_PASSWORD} (класс 7А)"))
        self.stdout.write(
            self.style.SUCCESS(f"  Учитель: T0001 или teacher@demo.local / {DEMO_PASSWORD}")
        )
