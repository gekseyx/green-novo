"""Аутентификация DRF платформы."""

from drf_spectacular.contrib.rest_framework_simplejwt import SimpleJWTScheme
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication


class LenientJWTAuthentication(JWTAuthentication):
    """
    JWT, который не блокирует публичные эндпоинты невалидным токеном.

    Стандартный JWTAuthentication выбрасывает 401 ещё до проверки AllowAny,
    если клиент прислал просроченный или повреждённый access token. Для
    публичного ресурса такой токен эквивалентен его отсутствию. На закрытых
    эндпоинтах контракт не меняется: пользователь остаётся анонимным, а
    IsAuthenticated по-прежнему отвечает 401.
    """

    def authenticate(self, request):
        try:
            return super().authenticate(request)
        except AuthenticationFailed:
            return None


class LenientJWTScheme(SimpleJWTScheme):
    """OpenAPI-схема LenientJWTAuthentication: тот же Bearer JWT, что и у simplejwt."""

    target_class = "core.authentication.LenientJWTAuthentication"
