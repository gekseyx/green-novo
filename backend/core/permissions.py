from django.conf import settings
from rest_framework.permissions import BasePermission


class IsOwner(BasePermission):
    """Доступ к объекту только для его владельца (поле owner)."""

    def has_object_permission(self, request, view, obj):
        return getattr(obj, "owner_id", None) == request.user.id


class IsServiceToken(BasePermission):
    """
    Доступ для доверенных сервисов (бот Max) по сервисному токену.

    Сервис передаёт заголовок X-Service-Token, значение задаётся в .env
    (SERVICE_TOKEN) одинаково у backend и сервиса.
    """

    header = "HTTP_X_SERVICE_TOKEN"

    def has_permission(self, request, view):
        expected = settings.SERVICE_TOKEN
        if not expected:  # токен не настроен — доступ закрыт
            return False
        return request.META.get(self.header) == expected
