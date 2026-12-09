from django.contrib.auth.models import AnonymousUser
from django.test import TestCase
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
from apps.plants.models import Plant, Status

from .permissions import manageable_plants, visible_plants, waterable_plants


class PlantAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.school = School.objects.create(name="Школа 1")
        cls.other_school = School.objects.create(name="Школа 2")
        school_class = SchoolClass.objects.create(school=cls.school, name="1А")
        cls.teacher = User.objects.create_user(
            username="T0001", role=User.Role.TEACHER, approved_at=timezone.now()
        )
        profile = TeacherProfile.objects.create(user=cls.teacher)
        cls.teacher_membership = SchoolMembership.objects.create(teacher=profile, school=cls.school)
        cls.student = User.objects.create_user(username="S0001", role=User.Role.STUDENT)
        student_profile = StudentProfile.objects.create(user=cls.student)
        cls.student_membership = ClassMembership.objects.create(
            student=student_profile, school_class=school_class
        )
        cls.other_student = User.objects.create_user(username="S0002", role=User.Role.STUDENT)
        cls.admin = User.objects.create_user(username="A0001", role=User.Role.ADMIN)
        status = Status.objects.create(name="Здоровое", color="#00aa00", order=1)
        plant_data = {
            "status": status,
            "place_description": "Класс",
            "planting_date": timezone.now(),
            "latitude": 44.72,
            "longitude": 37.77,
        }
        cls.own = Plant.objects.create(
            name="Моё", school=cls.school, responsible_user=cls.student, **plant_data
        )
        cls.unassigned = Plant.objects.create(name="Общее", school=cls.school, **plant_data)
        cls.assigned_other = Plant.objects.create(
            name="Другое", school=cls.school, responsible_user=cls.other_student, **plant_data
        )
        # В паспортизации пока нет проверки, что ответственный из той же школы.
        cls.foreign = Plant.objects.create(
            name="Чужая школа", school=cls.other_school, responsible_user=cls.student, **plant_data
        )

    def ids(self, queryset):
        return set(queryset.values_list("id", flat=True))

    def test_teacher_manages_and_waters_only_own_school(self):
        expected = {self.own.id, self.unassigned.id, self.assigned_other.id}
        self.assertEqual(self.ids(manageable_plants(self.teacher)), expected)
        self.assertEqual(self.ids(waterable_plants(self.teacher)), expected)

    def test_student_waters_assigned_and_unassigned_in_own_school_only(self):
        self.assertEqual(
            self.ids(waterable_plants(self.student)), {self.own.id, self.unassigned.id}
        )
        self.assertEqual(
            self.ids(visible_plants(self.student)),
            {self.own.id, self.unassigned.id, self.assigned_other.id},
        )
        self.assertFalse(manageable_plants(self.student).exists())

    def test_admin_may_read_but_cannot_manage_or_water(self):
        self.assertEqual(visible_plants(self.admin).count(), 4)
        self.assertFalse(manageable_plants(self.admin).exists())
        self.assertFalse(waterable_plants(self.admin).exists())

    def test_anonymous_and_inactive_users_are_denied(self):
        self.assertFalse(visible_plants(AnonymousUser()).exists())
        self.student.is_active = False
        self.student.save(update_fields=["is_active"])
        self.assertFalse(waterable_plants(self.student).exists())

    def test_unapproved_teacher_and_archived_memberships_are_denied(self):
        self.teacher.approved_at = None
        self.teacher.save(update_fields=["approved_at"])
        self.assertFalse(manageable_plants(self.teacher).exists())
        self.student_membership.archive()
        self.assertFalse(waterable_plants(self.student).exists())

    def test_archived_teacher_membership_and_student_class_are_denied(self):
        self.teacher_membership.archive()
        self.assertFalse(waterable_plants(self.teacher).exists())
        self.student_membership.school_class.archive()
        self.assertFalse(visible_plants(self.student).exists())

    def test_querysets_can_be_narrowed_by_caller(self):
        queryset = Plant.objects.filter(pk=self.unassigned.pk)
        self.assertEqual(self.ids(waterable_plants(self.student, queryset)), {self.unassigned.pk})

    def test_archived_plant_and_school_are_hidden(self):
        self.own.archive()
        self.other_school.archive()
        self.assertEqual(
            self.ids(visible_plants(self.admin)), {self.unassigned.id, self.assigned_other.id}
        )
