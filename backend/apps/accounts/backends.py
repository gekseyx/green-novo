from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q


class EmailOrUsernameBackend(ModelBackend):
    """
    Вход по username ИЛИ по email (регистронезависимо).

    Подключён в settings.AUTHENTICATION_BACKENDS; работает и для JWT
    (TokenObtainPairSerializer использует django.contrib.auth.authenticate).
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        user_model = get_user_model()
        if username is None:
            username = kwargs.get(user_model.USERNAME_FIELD)
        if not username or not password:
            return None
        try:
            user = user_model.objects.get(
                Q(username__iexact=username) | Q(email__iexact=username)
            )
        except user_model.DoesNotExist:
            # Холостое хеширование против атак по времени ответа.
            user_model().set_password(password)
            return None
        except user_model.MultipleObjectsReturned:
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
