import uuid

from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

from core.models import BaseModel


class UserManager(DjangoUserManager):
    """Менеджер пользователя: отсутствие email сохраняется как NULL, а не ""."""

    @classmethod
    def normalize_email(cls, email):
        return None if email is None else super().normalize_email(email)


class User(AbstractUser):
    """
    Учётная запись платформы Green Novo.

    Роли и формат username — буква категории + 4 цифры, генерируется системой
    (см. generate_username):
      - A0000 — администратор: координирует все школы; создаётся только
        администратором через админ-панель Django;
      - T0000 — учитель: работает в нескольких школах (SchoolMembership),
        отвечает за классы; решение по учётной записи принимает администратор
        либо ответственный учитель школы, за которой учитель закреплён
        (School.responsible_teacher); до утверждения вход в платформу закрыт;
      - S0000 — школьник: привязан к классам/группам (ClassMembership),
        модерации не требует.

    Вход — по username или по email (apps/accounts/backends.py). Email
    хранится у учителей и администраторов, у школьников NULL. Неавторизованный
    пользователь — не сущность БД, а режим доступа (анонимные запросы).
    """

    class Role(models.TextChoices):
        ADMIN = "admin", "Администратор"
        TEACHER = "teacher", "Учитель"
        STUDENT = "student", "Школьник"

    ROLE_PREFIXES = {Role.ADMIN: "A", Role.TEACHER: "T", Role.STUDENT: "S"}
    CODE_DIGITS = 4

    class ModerationStatus(models.TextChoices):
        """Вычисляется по approved_at / rejected_at (см. moderation_status)."""

        PENDING = "pending", "На согласовании"
        APPROVED = "approved", "Утверждён"
        REJECTED = "rejected", "Отклонён"

    role = models.CharField("Роль", max_length=20, choices=Role.choices, default=Role.STUDENT)
    # У школьников email нет (NULL); NULL-значения не нарушают уникальность.
    # Менеджер UserManager сохраняет отсутствие email как NULL.
    email = models.EmailField("Email", unique=True, null=True, blank=True)
    email_verified_at = models.DateTimeField("Email подтверждён", null=True, blank=True)
    # Модерация учителей: решение одно — либо утверждён, либо отклонён
    # (ограничение moderation_decision_exclusive).
    approved_at = models.DateTimeField("Утверждён модератором", null=True, blank=True)
    approved_by = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="approved_users",
        verbose_name="Кем утверждён",
    )
    rejected_at = models.DateTimeField("Отклонён модератором", null=True, blank=True)
    rejected_by = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="rejected_users",
        verbose_name="Кем отклонён",
    )
    rejection_reason = models.CharField("Причина отказа", max_length=500, blank=True)
    archived_at = models.DateTimeField("Заархивировано", null=True, blank=True)

    objects = UserManager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(username__regex=r"^[ATS][0-9]{4}$"),
                name="username_category_code_format",
            ),
            # Решение модерации одно: утверждён и отклонён одновременно быть не может.
            models.CheckConstraint(
                condition=Q(approved_at__isnull=True) | Q(rejected_at__isnull=True),
                name="moderation_decision_exclusive",
            ),
        ]
        verbose_name = "Пользователь"
        verbose_name_plural = "Пользователи"

    def __str__(self) -> str:
        return f"{self.username} ({self.get_role_display()})"

    @classmethod
    def generate_username(cls, role: str) -> str:
        """
        Следующий свободный username категории: A0001, T0001, S0001, ...

        Номера не переиспользуются (max+1), чтобы освобождённые коды не
        доставались новым пользователям. При одновременной регистрации двух
        пользователей возможен IntegrityError — вызывающий код должен
        повторить генерацию.
        """
        try:
            prefix = cls.ROLE_PREFIXES[role]
        except KeyError as exc:
            raise ValueError(f"Неизвестная роль: {role}") from exc
        last = (
            cls.objects.filter(username__startswith=prefix)
            .order_by("-username")
            .values_list("username", flat=True)
            .first()
        )
        number = int(last[len(prefix):]) + 1 if last else 1
        if number >= 10 ** cls.CODE_DIGITS:
            raise RuntimeError(f"Исчерпан диапазон кодов для категории {prefix}")
        return f"{prefix}{number:0{cls.CODE_DIGITS}d}"

    @property
    def is_email_verified(self) -> bool:
        return self.email_verified_at is not None

    @property
    def is_approved(self) -> bool:
        return self.approved_at is not None

    @property
    def is_rejected(self) -> bool:
        return self.rejected_at is not None

    @property
    def moderation_status(self) -> str:
        return (
            self.ModerationStatus.APPROVED
            if self.is_approved
            else self.ModerationStatus.REJECTED
            if self.is_rejected
            else self.ModerationStatus.PENDING
        )

    @property
    def is_archived(self) -> bool:
        return self.archived_at is not None

    def mark_email_verified(self) -> None:
        self.email_verified_at = timezone.now()
        self.save(update_fields=["email_verified_at"])

    def approve(self, approver: "User") -> None:
        """
        Утверждение учётной записи учителя (шаг модерации).

        Решение может принять администратор либо учитель, ответственный
        за школу (School.responsible_teacher), за которой закреплён
        утверждаемый. Утверждение отклонённого снимает запись об отклонении
        (пересмотр решения).
        """
        self._validate_moderator(approver)
        self.approved_at = timezone.now()
        self.approved_by = approver
        self.rejected_at = None
        self.rejected_by = None
        self.rejection_reason = ""
        self.save(
            update_fields=[
                "approved_at", "approved_by", "rejected_at", "rejected_by", "rejection_reason",
            ]
        )

    def reject(self, moderator: "User", reason: str = "") -> None:
        """
        Отклонение учётной записи учителя (шаг модерации).

        Права модератора — как в approve(). Отклонить можно только учителя
        без решения: для отзыва доступа утверждённой учётной записи служит
        архив (archive()).
        """
        self._validate_moderator(moderator)
        if self.is_approved:
            raise ValidationError(
                "Учётная запись уже утверждена; для отзыва доступа перенесите её в архив."
            )
        self.rejected_at = timezone.now()
        self.rejected_by = moderator
        self.rejection_reason = reason.strip()
        self.save(update_fields=["rejected_at", "rejected_by", "rejection_reason"])

    def _validate_moderator(self, moderator: "User") -> None:
        candidate_profile = TeacherProfile.objects.filter(user=self).first()
        if candidate_profile is None:
            raise ValidationError("Модерация применима только к учётным записям учителей.")
        if moderator.pk == self.pk:
            raise ValidationError("Нельзя изменить статус собственной учётной записи.")
        if moderator.role == self.Role.ADMIN:
            return
        moderator_profile = TeacherProfile.objects.filter(user=moderator).first()
        candidate_schools = SchoolMembership.objects.filter(
            teacher=candidate_profile, archived_at__isnull=True
        ).values_list("school_id", flat=True)
        is_responsible_of_candidate_school = (
            moderator.role == self.Role.TEACHER
            and moderator.is_approved
            and moderator_profile is not None
            and School.objects.filter(
                responsible_teacher=moderator_profile, pk__in=candidate_schools
            ).exists()
        )
        if not is_responsible_of_candidate_school:
            raise ValidationError(
                "Решение по учителю может принять администратор или ответственный "
                "учитель школы, за которой учитель закреплён."
            )

    def archive(self) -> None:
        """Перенести учётную запись в архив (вместо удаления); вход отключается."""
        self.archived_at = timezone.now()
        self.is_active = False
        self.save(update_fields=["archived_at", "is_active"])

    def restore(self) -> None:
        """Вернуть учётную запись из архива."""
        self.archived_at = None
        self.is_active = True
        self.save(update_fields=["archived_at", "is_active"])


class School(BaseModel):
    """
    Школа. Создаётся администратором (он координирует все школы); название
    и классы меняют администратор и ответственный учитель школы.

    Ответственный учитель указывается в карточке школы отдельной связью
    с профилем учителя (TeacherProfile): у школы не более одного
    ответственного, учитель может быть ответственным в нескольких школах.
    """

    name = models.CharField("Название", max_length=200, unique=True)
    responsible_teacher = models.ForeignKey(
        "TeacherProfile",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="responsible_schools",
        verbose_name="Ответственный учитель",
    )

    class Meta:
        ordering = ["name"]
        verbose_name = "Школа"
        verbose_name_plural = "Школы"

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        # Ответственный учитель должен быть закреплён за этой школой и утверждён.
        if self.responsible_teacher_id and self.pk:
            attached = SchoolMembership.objects.filter(
                teacher_id=self.responsible_teacher_id, school_id=self.pk, archived_at__isnull=True
            ).exists()
            if not attached:
                raise ValidationError(
                    {"responsible_teacher": "Учитель не закреплён за этой школой."}
                )
            if self.responsible_teacher.user.role != User.Role.TEACHER or not (
                self.responsible_teacher.user.is_approved
            ):
                raise ValidationError(
                    {"responsible_teacher": "Учитель ещё не утверждён модератором."}
                )


class TeacherProfile(BaseModel):
    """Профиль учителя: метка роли; школы учителя — в SchoolMembership."""

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="teacher_profile", verbose_name="Пользователь"
    )

    class Meta:
        verbose_name = "Профиль учителя"
        verbose_name_plural = "Профили учителей"

    def __str__(self) -> str:
        return str(self.user)


class SchoolMembership(BaseModel):
    """
    Закрепление учителя за школой. Важные данные: открепление — архив
    записи (archive()), а не удаление.
    """

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.PROTECT,
        related_name="school_memberships",
        verbose_name="Учитель",
    )
    school = models.ForeignKey(
        School,
        on_delete=models.PROTECT,
        related_name="teacher_memberships",
        verbose_name="Школа",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["teacher", "school"], name="uniq_teacher_per_school"),
        ]
        verbose_name = "Закрепление учителя за школой"
        verbose_name_plural = "Закрепления учителей за школами"

    def __str__(self) -> str:
        return f"{self.teacher} — {self.school}"


class SchoolClass(BaseModel):
    """
    Класс или группа в школе. За классом закреплён ответственный учитель
    (у учителя — несколько классов).

    QR-ссылка приглашения учеников строится от invite_uuid класса: при
    целочисленном PK сам идентификатор негадуемым не является, поэтому
    публичный ключ ссылки хранится отдельным полем (unguessable).
    """

    school = models.ForeignKey(
        School, on_delete=models.CASCADE, related_name="classes", verbose_name="Школа"
    )
    teacher = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="classes",
        verbose_name="Ответственный учитель",
    )
    name = models.CharField("Название", max_length=50)  # например «7А»
    invite_uuid = models.UUIDField(
        "Код приглашения", default=uuid.uuid4, unique=True, editable=False
    )

    class Meta:
        # Имя уникально среди действующих классов школы: имя заархивированного
        # класса можно использовать снова.
        constraints = [
            models.UniqueConstraint(
                fields=["school", "name"],
                condition=Q(archived_at__isnull=True),
                name="uniq_class_name_per_school",
            ),
        ]
        ordering = ["school__name", "name"]
        verbose_name = "Класс"
        verbose_name_plural = "Классы"

    def __str__(self) -> str:
        return f"{self.school} — {self.name}"

    def regenerate_invite_uuid(self) -> None:
        """Перевыпустить код приглашения (при компрометации ссылки)."""
        self.invite_uuid = uuid.uuid4()
        self.save(update_fields=["invite_uuid"])

    def clean(self) -> None:
        # Учитель, закреплённый за классом, должен быть закреплён за школой
        # класса и утверждён. (Кросс-табличное правило: проверяется в формах,
        # админке и API-слое.)
        if self.teacher_id and self.school_id:
            profile = getattr(self.teacher, "teacher_profile", None)
            attached = profile is not None and SchoolMembership.objects.filter(
                teacher=profile, school_id=self.school_id, archived_at__isnull=True
            ).exists()
            if not attached:
                raise ValidationError({"teacher": "Учитель не закреплён за этой школой."})
            if self.teacher.role != User.Role.TEACHER or not self.teacher.is_approved:
                raise ValidationError({"teacher": "Учитель ещё не утверждён модератором."})


class StudentProfile(BaseModel):
    """
    Профиль школьника: персональных данных нет — учитель ведёт соответствие
    «код -> ученик» вне платформы. Классы/группы ученика — в ClassMembership.

    Идентификатор входа — username школьника вида S0000 (генерируется на
    User); код уникален глобально, поэтому вход работает по паре
    «код + пароль» без выбора школы.
    """

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="student_profile", verbose_name="Пользователь"
    )

    class Meta:
        verbose_name = "Профиль школьника"
        verbose_name_plural = "Профили школьников"

    def __str__(self) -> str:
        return str(self.user)


class ClassMembership(BaseModel):
    """
    Привязка ученика к классу/группе. Важные данные: отключение от класса —
    архив записи (archive()), а не удаление.
    """

    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.PROTECT,
        related_name="class_memberships",
        verbose_name="Ученик",
    )
    school_class = models.ForeignKey(
        SchoolClass,
        on_delete=models.PROTECT,
        related_name="memberships",
        verbose_name="Класс",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["student", "school_class"], name="uniq_student_per_class"
            ),
        ]
        verbose_name = "Привязка ученика к классу"
        verbose_name_plural = "Привязки учеников к классам"

    def __str__(self) -> str:
        return f"{self.student} ({self.school_class})"
