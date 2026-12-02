# Удаление старых связей «одна школа у учителя» и «один класс у ученика»;
# School.responsible_teacher: OneToOne -> ForeignKey (не более одного
# ответственного у школы, один учитель может отвечать за несколько школ);
# уникальность имён классов — только среди действующих.
# МИГРАЦИЯ НЕОБРАТИМА: старым обязательным полям нечего вернуть, как только
# учителю добавили вторую школу или ученика подключили ко второму классу.
# Откат — только восстановлением базы из резервной копии.

import django.db.models.deletion
from django.db import migrations, models
from django.db.migrations.exceptions import IrreversibleError


def do_nothing(apps, schema_editor):
    pass


def refuse_rollback(apps, schema_editor):
    raise IrreversibleError(
        "Миграция необратима: старые поля «одна школа у учителя» и «один класс "
        "у ученика» удалены. Для отката восстановите базу из резервной копии."
    )


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0002_schoolmembership_classmembership_user_rejection'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='studentprofile',
            name='school',
        ),
        migrations.RemoveField(
            model_name='studentprofile',
            name='school_class',
        ),
        migrations.RemoveField(
            model_name='teacherprofile',
            name='school',
        ),
        migrations.AlterField(
            model_name='school',
            name='responsible_teacher',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='responsible_schools', to='accounts.teacherprofile', verbose_name='Ответственный учитель'),
        ),
        migrations.RemoveConstraint(
            model_name='schoolclass',
            name='uniq_class_name_per_school',
        ),
        migrations.AddConstraint(
            model_name='schoolclass',
            constraint=models.UniqueConstraint(condition=models.Q(('archived_at__isnull', True)), fields=('school', 'name'), name='uniq_class_name_per_school'),
        ),
        # Страж: при откате операции выполняются в обратном порядке, и эта
        # срабатывает первой — откат прекращается до изменения схемы.
        migrations.RunPython(do_nothing, refuse_rollback),
    ]
