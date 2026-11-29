from django.urls import path
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
    TokenVerifyView,
)

from .views import (
    BotExchangeView,
    BotLinkCodeView,
    MeView,
    StudentRegistrationClassView,
    StudentRegistrationView,
    TeacherClassesView,
)

urlpatterns = [
    # JWT
    path("token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("token/verify/", TokenVerifyView.as_view(), name="token_verify"),
    # Профиль
    path("me/", MeView.as_view(), name="me"),
    # Регистрация учеников: учитель получает ссылку от класса (UUID), ученик
    # по ней создаёт учётную запись
    path("teacher/classes/", TeacherClassesView.as_view(), name="teacher_classes"),
    path(
        "student-registration/class/<uuid:class_id>/",
        StudentRegistrationClassView.as_view(),
        name="student_registration_class",
    ),
    path("student-registration/", StudentRegistrationView.as_view(), name="student_registration"),
    # Привязка бота Max
    path("bot/link-code/", BotLinkCodeView.as_view(), name="bot_link_code"),
    path("bot/exchange/", BotExchangeView.as_view(), name="bot_exchange"),
]
