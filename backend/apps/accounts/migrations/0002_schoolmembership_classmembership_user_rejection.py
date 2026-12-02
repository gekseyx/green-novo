# Новые сущности «Школы» и «Преподаватели»: закрепления учителей за школами,
# привязки учеников к классам, поля отклонения на модерации.
# Только добавляющая операция + перенос данных из старых полей (которые
# удаляются в 0003); обратима. Сценарии — docs/accounts/01-scenarios.md,
# модель — docs/05-data-model.md.

import apps.accounts.models
import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models


def copy_school_and_class_links(apps, schema_editor):
    """Старые связи (одна школа у учителя, один класс у ученика) → закрепления и привязки."""
    TeacherProfile = apps.get_model("accounts", "TeacherProfile")
    StudentProfile = apps.get_model("accounts", "StudentProfile")
    SchoolMembership = apps.get_model("accounts", "SchoolMembership")
    ClassMembership = apps.get_model("accounts", "ClassMembership")

    SchoolMembership.objects.bulk_create(
        SchoolMembership(
            teacher_id=profile.pk, school_id=profile.school_id, created_at=profile.created_at
        )
        for profile in TeacherProfile.objects.all()
    )
    ClassMembership.objects.bulk_create(
        ClassMembership(
            student_id=profile.pk,
            school_class_id=profile.school_class_id,
            created_at=profile.created_at,
        )
        for profile in StudentProfile.objects.all()
    )


def remove_copied_links(apps, schema_editor):
    apps.get_model("accounts", "ClassMembership").objects.all().delete()
    apps.get_model("accounts", "SchoolMembership").objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0001_initial'),
        ('auth', '0012_alter_user_first_name_max_length'),
    ]

    operations = [
        migrations.CreateModel(
            name='ClassMembership',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Обновлено')),
                ('archived_at', models.DateTimeField(blank=True, null=True, verbose_name='Заархивировано')),
                ('school_class', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='memberships', to='accounts.schoolclass', verbose_name='Класс')),
                ('student', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='class_memberships', to='accounts.studentprofile', verbose_name='Ученик')),
            ],
            options={
                'verbose_name': 'Привязка ученика к классу',
                'verbose_name_plural': 'Привязки учеников к классам',
                'constraints': [models.UniqueConstraint(fields=('student', 'school_class'), name='uniq_student_per_class')],
            },
        ),
        migrations.CreateModel(
            name='SchoolMembership',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Обновлено')),
                ('archived_at', models.DateTimeField(blank=True, null=True, verbose_name='Заархивировано')),
                ('school', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='teacher_memberships', to='accounts.school', verbose_name='Школа')),
                ('teacher', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='school_memberships', to='accounts.teacherprofile', verbose_name='Учитель')),
            ],
            options={
                'verbose_name': 'Закрепление учителя за школой',
                'verbose_name_plural': 'Закрепления учителей за школами',
                'constraints': [models.UniqueConstraint(fields=('teacher', 'school'), name='uniq_teacher_per_school')],
            },
        ),
        migrations.AlterModelManagers(
            name='user',
            managers=[
                ('objects', apps.accounts.models.UserManager()),
            ],
        ),
        migrations.AddField(
            model_name='user',
            name='rejected_at',
            field=models.DateTimeField(blank=True, null=True, verbose_name='Отклонён модератором'),
        ),
        migrations.AddField(
            model_name='user',
            name='rejected_by',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='rejected_users', to=settings.AUTH_USER_MODEL, verbose_name='Кем отклонён'),
        ),
        migrations.AddField(
            model_name='user',
            name='rejection_reason',
            field=models.CharField(blank=True, max_length=500, verbose_name='Причина отказа'),
        ),
        migrations.AlterField(
            model_name='user',
            name='approved_at',
            field=models.DateTimeField(blank=True, null=True, verbose_name='Утверждён модератором'),
        ),
        migrations.AlterField(
            model_name='user',
            name='approved_by',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='approved_users', to=settings.AUTH_USER_MODEL, verbose_name='Кем утверждён'),
        ),
        migrations.AddConstraint(
            model_name='user',
            constraint=models.CheckConstraint(condition=models.Q(('approved_at__isnull', True), ('rejected_at__isnull', True), _connector='OR'), name='moderation_decision_exclusive'),
        ),
        # Перенос данных — старые поля ещё на месте (удаление в 0003)
        migrations.RunPython(copy_school_and_class_links, remove_copied_links),
    ]
