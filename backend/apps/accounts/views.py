import secrets

from django.core.cache import cache
from rest_framework import status
from rest_framework.generics import RetrieveUpdateAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import IsServiceToken

from .models import User
from .serializers import BotExchangeSerializer, BotLinkCodeSerializer, UserSerializer

LINK_CODE_TTL_SECONDS = 600  # 10 минут на привязку
LINK_CODE_CACHE_PREFIX = "accounts:bot-link:"


class MeView(RetrieveUpdateAPIView):
    """GET/PATCH /api/v1/auth/me/ — профиль текущего пользователя."""

    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user


class BotLinkCodeView(APIView):
    """
    POST /api/v1/auth/bot/link-code/ — создать одноразовый код привязки
    аккаунта Max к текущему пользователю платформы.

    Код живёт LINK_CODE_TTL_SECONDS и хранится в кэше Django
    (для продакшена кэш переключается на Redis в настройках).
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        code = f"{secrets.randbelow(1_000_000):06d}"
        cache.set(f"{LINK_CODE_CACHE_PREFIX}{code}", request.user.pk, LINK_CODE_TTL_SECONDS)
        serializer = BotLinkCodeSerializer({"code": code, "ttl_seconds": LINK_CODE_TTL_SECONDS})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class BotExchangeView(APIView):
    """
    POST /api/v1/auth/bot/exchange/ — ТОЛЬКО для бота (X-Service-Token).

    Принимает код привязки и возвращает, к какому пользователю платформы
    он привязан. Код одноразовый: после обмена удаляется из кэша.
    """

    authentication_classes = []  # авторизация сервисным токеном, не JWT
    permission_classes = [IsServiceToken]

    def post(self, request):
        serializer = BotExchangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        code = serializer.validated_data["code"]
        cache_key = f"{LINK_CODE_CACHE_PREFIX}{code}"
        user_pk = cache.get(cache_key)
        if user_pk is None:
            return Response(
                {"detail": "Код не найден или истёк."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        cache.delete(cache_key)
        user = User.objects.get(pk=user_pk)
        return Response({"user_id": str(user.pk), "username": user.username})
