from rest_framework import serializers

from .models import User


class UserSerializer(serializers.ModelSerializer):
    """Профиль пользователя. Поля расширяются вместе с моделью User."""

    class Meta:
        model = User
        fields = [
            "id", "username", "email", "first_name", "last_name", "role",
            "email_verified_at", "approved_at", "date_joined",
        ]
        read_only_fields = [
            "id", "username", "role", "email_verified_at", "approved_at", "date_joined",
        ]


class BotLinkCodeSerializer(serializers.Serializer):
    code = serializers.CharField(read_only=True)
    ttl_seconds = serializers.IntegerField(read_only=True)


class BotExchangeSerializer(serializers.Serializer):
    """Вход для бота: обмен кода привязки на данные пользователя платформы."""

    code = serializers.CharField(min_length=4, max_length=16)
