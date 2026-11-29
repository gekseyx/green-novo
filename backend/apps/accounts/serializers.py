from rest_framework import serializers

from .models import SchoolClass, User


class UserSerializer(serializers.ModelSerializer):
    """
    Профиль пользователя. Поля расширяются вместе с моделью User.

    profile — контекст роли для раздела «Профиль» приложения:
      school / school_class — школа и класс (класс только у школьника);
      responsible — ответственный учитель: у школьника — учитель его класса,
      у учителя — ответственный учитель его школы (School.responsible_teacher).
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
            return {
                "school": student_profile.school.name,
                "school_class": student_profile.school_class.name,
                "responsible": self._teacher_repr(student_profile.school_class.teacher),
            }
        teacher_profile = getattr(obj, "teacher_profile", None)
        if teacher_profile is not None:
            responsible = teacher_profile.school.responsible_teacher
            return {
                "school": teacher_profile.school.name,
                "school_class": None,
                "responsible": self._teacher_repr(responsible.user if responsible else None),
            }
        # Администратор ни к школе, ни к классу не привязан.
        return {"school": None, "school_class": None, "responsible": None}

    @staticmethod
    def _teacher_repr(user: User | None) -> dict | None:
        if user is None:
            return None
        name = f"{user.last_name} {user.first_name}".strip()
        return {"username": user.username, "name": name or None}


class TeacherClassSerializer(serializers.ModelSerializer):
    """Класс в форме регистрации учеников (видит ответственный учитель)."""

    school_name = serializers.CharField(source="school.name", read_only=True)

    class Meta:
        model = SchoolClass
        fields = ["id", "name", "school_name"]


class StudentRegistrationSerializer(serializers.Serializer):
    """
    Регистрация школьника по ссылке класса (публичная форма).

    class_id — UUID класса из ссылки; класс проверяется на существование
    и на «не заархивирован». Пароль проверяется стандартными валидаторами
    Django (AUTH_PASSWORD_VALIDATORS) во view.
    """

    class_id = serializers.UUIDField()
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    def validate_class_id(self, value):
        school_class = (
            SchoolClass.objects.select_related("school")
            .filter(pk=value, archived_at__isnull=True)
            .first()
        )
        if school_class is None:
            raise serializers.ValidationError("Класс не найден или заархивирован.")
        self.context["school_class"] = school_class
        return value


class BotLinkCodeSerializer(serializers.Serializer):
    code = serializers.CharField(read_only=True)
    ttl_seconds = serializers.IntegerField(read_only=True)


class BotExchangeSerializer(serializers.Serializer):
    """Вход для бота: обмен кода привязки на данные пользователя платформы."""

    code = serializers.CharField(min_length=4, max_length=16)
