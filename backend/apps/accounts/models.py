from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

from core.models import UUIDModel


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
      - T0000 — учитель: работает в одной школе, отвечает за классы;
        регистрация с верификацией email и подтверждением администратором
        либо ответственным учителем его школы (School.responsible_teacher);
      - S0000 — школьник: привязан к классу при создании, модерации не требует.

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

    role = models.CharField("Роль", max_length=20, choices=Role.choices, default=Role.STUDENT)
    # У школьников email нет (NULL); NULL-значения не нарушают уникальность.
    # Менеджер UserManager сохраняет отсутствие email как NULL.
    email = models.EmailField("Email", unique=True, null=True, blank=True)
    email_verified_at = models.DateTimeField("Email подтверждён", null=True, blank=True)
    approved_at = models.DateTimeField("Подтверждён модератором", null=True, blank=True)
    approved_by = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="approved_users",
        verbose_name="Кем подтверждён",
    )
    archived_at = models.DateTimeField("Заархивировано", null=True, blank=True)

    objects = UserManager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(username__regex=r"^[ATS][0-9]{4}$"),
                name="username_category_code_format",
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
    def is_archived(self) -> bool:
        return self.archived_at is not None

    def mark_email_verified(self) -> None:
        self.email_verified_at = timezone.now()
        self.save(update_fields=["email_verified_at"])

    def approve(self, approver: "User") -> None:
        """
        Подтверждение учётной записи учителя (шаг модерации).

        Подтвердить может:
          - администратор (координирует все школы);
          - учитель, ответственный за школу (School.responsible_teacher),
            в которой работает верифицируемый учитель.
        """
        self._validate_approver(approver)
        self.approved_at = timezone.now()
        self.approved_by = approver
        self.save(update_fields=["approved_at", "approved_by"])

    def _validate_approver(self, approver: "User") -> None:
        candidate_profile = TeacherProfile.objects.filter(user=self).first()
        if candidate_profile is None:
            raise ValidationError("Модерация применима только к учётным записям учителей.")
        if approver.pk == self.pk:
            raise ValidationError("Нельзя подтвердить собственную учётную запись.")
        if approver.role == self.Role.ADMIN:
            return
        approver_profile = TeacherProfile.objects.filter(user=approver).first()
        is_responsible_of_same_school = approver_profile is not None and School.objects.filter(
            responsible_teacher=approver_profile, pk=candidate_profile.school_id
        ).exists()
        if not is_responsible_of_same_school:
            raise ValidationError(
                "Подтвердить учётную запись может администратор "
                "или ответственный учитель той же школы."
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


class School(UUIDModel):
    """
    Школа. Создаётся и ведётся администратором (он координирует все школы).

    Ответственный учитель школы указывается в карточке школы отдельной
    связью 1-1 на профиль учителя (TeacherProfile): у школы ровно один
    ответственный, а профиль может отвечать максимум за одну школу.
    """

    name = models.CharField("Название", max_length=200, unique=True)
    responsible_teacher = models.OneToOneField(
        "TeacherProfile",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="responsible_school",
        verbose_name="Ответственный учитель",
    )

    class Meta:
        ordering = ["name"]
        verbose_name = "Школа"
        verbose_name_plural = "Школы"

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        # Ответственный учитель должен работать в этой школе.
        if self.responsible_teacher_id and self.pk:
            if self.responsible_teacher.school_id != self.pk:
                raise ValidationError(
                    {"responsible_teacher": "Учитель работает в другой школе."}
                )


class TeacherProfile(UUIDModel):
    """Профиль учителя: ровно одна школа на учителя, отвечает за классы."""

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="teacher_profile", verbose_name="Пользователь"
    )
    school = models.ForeignKey(
        School, on_delete=models.PROTECT, related_name="teachers", verbose_name="Школа"
    )

    class Meta:
        verbose_name = "Профиль учителя"
        verbose_name_plural = "Профили учителей"

    def __str__(self) -> str:
        return f"{self.user} — {self.school}"


class SchoolClass(UUIDModel):
    """
    Класс в школе. Учителя выбирают/добавляют классы на своей странице;
    за классом закреплён ответственный учитель (у учителя — несколько классов).

    QR-ссылка регистрации учеников строится от UUID класса (unguessable).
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

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["school", "name"], name="uniq_class_name_per_school"),
        ]
        ordering = ["school__name", "name"]
        verbose_name = "Класс"
        verbose_name_plural = "Классы"

    def __str__(self) -> str:
        return f"{self.school} — {self.name}"

    def clean(self) -> None:
        # Учитель, закреплённый за классом, должен работать в школе класса.
        # (Кросс-табличное правило: проверяется в формах/админке и API-слое.)
        if self.teacher_id and self.school_id:
            profile = getattr(self.teacher, "teacher_profile", None)
            if profile and profile.school_id != self.school_id:
                raise ValidationError({"teacher": "Учитель работает в другой школе."})


class StudentProfile(UUIDModel):
    """
    Профиль школьника: заранее привязан к конкретному классу, создаётся по
    QR-ссылке класса, дополнительной модерации не требует. ФИО и прочие
    персональные данные в системе не хранятся — учитель ведёт соответствие
    «код -> ученик» вне платформы.

    Идентификатор входа — username школьника вида S0000 (генерируется на
    User); код уникален глобально, поэтому вход работает по паре
    «код + пароль» без выбора школы.
    """

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="student_profile", verbose_name="Пользователь"
    )
    # Школа денормализована из класса для быстрых проверок и выборок.
    school = models.ForeignKey(
        School, on_delete=models.PROTECT, related_name="students", verbose_name="Школа"
    )
    school_class = models.ForeignKey(
        SchoolClass, on_delete=models.PROTECT, related_name="students", verbose_name="Класс"
    )

    class Meta:
        verbose_name = "Профиль школьника"
        verbose_name_plural = "Профили школьников"

    def __str__(self) -> str:
        return f"{self.user.username} ({self.school_class})"

    def clean(self) -> None:
        if self.school_id and self.school_class_id:
            if self.school_class.school_id != self.school_id:
                raise ValidationError({"school_class": "Класс принадлежит другой школе."})
