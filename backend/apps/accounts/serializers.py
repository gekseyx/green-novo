from rest_framework import serializers

from .models import ClassMembership, School, SchoolClass, User


def user_repr(user: User | None) -> dict | None:
    """Краткое представление пользователя для вложенных полей API."""
    if user is None:
        return None
    name = f"{user.last_name} {user.first_name}".strip()
    return {"user_id": user.pk, "username": user.username, "name": name or None}


class UserSerializer(serializers.ModelSerializer):
    """
    Профиль пользователя. Поля расширяются вместе с моделью User.

    profile — контекст роли (разделы «Профиль», «Школы»):
      classes — классы/группы школьника (школа и учитель класса прилагаются);
      schools — школы учителя с признаком «ответственный»;
      у администратора оба списка пустые.
    """

    role_display = serializers.CharField(source="get_role_display", read_only=True)
    profile = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id", "username", "email", "first_name", "last_name", "role",
            "role_display", "profile", "email_verified_at", "approved_at", "date_joined",
        ]
        read_only_fields = [
            "id", "username", "role", "role_display", "profile",
            "email_verified_at", "approved_at", "date_joined",
        ]

    def get_profile(self, obj: User) -> dict:
        student_profile = getattr(obj, "student_profile", None)
        if student_profile is not None:
            memberships = (
                ClassMembership.objects.filter(
                    student=student_profile, archived_at__isnull=True
                )
                .select_related("school_class__school", "school_class__teacher")
                .order_by("school_class__school__name", "school_class__name")
            )
            return {
                "classes": [
                    {
                        "id": str(m.school_class_id),
                        "invite_uuid": str(m.school_class.invite_uuid),
                        "name": m.school_class.name,
                        "school": {
                            "id": str(m.school_class.school_id),
                            "name": m.school_class.school.name,
                        },
                        "teacher": user_repr(m.school_class.teacher),
                    }
                    for m in memberships
                ],
                "schools": [],
            }
        teacher_profile = getattr(obj, "teacher_profile", None)
        if teacher_profile is not None:
            schools = School.objects.filter(
                teacher_memberships__teacher=teacher_profile,
                teacher_memberships__archived_at__isnull=True,
                archived_at__isnull=True,
            ).order_by("name")
            responsible_ids = set(
                School.objects.filter(
                    responsible_teacher=teacher_profile, archived_at__isnull=True
                ).values_list("id", flat=True)
            )
            return {
                "classes": [],
                "schools": [
                    {"id": str(s.id), "name": s.name, "is_responsible": s.id in responsible_ids}
                    for s in schools
                ],
            }
        # Администратор ни к школе, ни к классу не привязан.
        return {"classes": [], "schools": []}


class TeacherClassSerializer(serializers.ModelSerializer):
    """Класс в форме регистрации учеников (видит ответственный учитель)."""

    school_name = serializers.CharField(source="school.name", read_only=True)

    class Meta:
        model = SchoolClass
        fields = ["id", "invite_uuid", "name", "school_name"]


class StudentRegistrationSerializer(serializers.Serializer):
    """
    Регистрация школьника по ссылке класса (публичная форма).

    invite_uuid — код приглашения класса из ссылки (SchoolClass.invite_uuid);
    класс проверяется на существование и на «не заархивирован». Пароль
    проверяется стандартными валидаторами Django (AUTH_PASSWORD_VALIDATORS)
    во view.
    """

    invite_uuid = serializers.UUIDField()
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    def validate_invite_uuid(self, value):
        school_class = (
            SchoolClass.objects.select_related("school")
            .filter(invite_uuid=value, archived_at__isnull=True)
            .first()
        )
        if school_class is None:
            raise serializers.ValidationError("Класс не найден или заархивирован.")
        self.context["school_class"] = school_class
        return value


class TeacherRegistrationSerializer(serializers.Serializer):
    """
    Заявка учителя (публичная форма): email, ФИО, пароль, школа.

    Учётная запись создаётся «на согласовании»; решение — администратор или
    ответственный учитель выбранной школы. Пароль дополнительно проверяется
    стандартными валидаторами Django во view.
    """

    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, style={"input_type": "password"})
    school_id = serializers.IntegerField(min_value=1)

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Пользователь с таким email уже зарегистрирован.")
        return value

    def validate_school_id(self, value):
        school = School.objects.filter(pk=value, archived_at__isnull=True).first()
        if school is None:
            raise serializers.ValidationError("Школа не найдена.")
        self.context["school"] = school
        return value


class RejectReasonSerializer(serializers.Serializer):
    """Причина отклонения учителя (необязательная)."""

    reason = serializers.CharField(required=False, default="", allow_blank=True, max_length=500)


class SchoolCreateSerializer(serializers.Serializer):
    """Создание школы (администратор)."""

    name = serializers.CharField(max_length=200)


class SchoolUpdateSerializer(serializers.Serializer):
    """
    Изменение школы: name — администратор и ответственный учитель школы;
    responsible_teacher_id (id пользователя) — только администратор.
    """

    name = serializers.CharField(required=False, max_length=200)
    responsible_teacher_id = serializers.IntegerField(required=False, min_value=1)


class ClassCreateSerializer(serializers.Serializer):
    """Создание класса/группы в школе."""

    name = serializers.CharField(max_length=50)
    teacher_id = serializers.IntegerField(required=False, min_value=1)


class ClassUpdateSerializer(serializers.Serializer):
    """Изменение класса/группы: название и ответственный учитель (null — снять)."""

    name = serializers.CharField(required=False, max_length=50)
    teacher_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)


class JoinClassSerializer(serializers.Serializer):
    """Подключение авторизованного ученика к классу по ссылке."""

    invite_uuid = serializers.UUIDField()


class BotLinkCodeSerializer(serializers.Serializer):
    code = serializers.CharField(read_only=True)
    ttl_seconds = serializers.IntegerField(read_only=True)


class BotExchangeSerializer(serializers.Serializer):
    """Вход для бота: обмен кода привязки на данные пользователя платформы."""

    code = serializers.CharField(min_length=4, max_length=16)
