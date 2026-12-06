from django.urls import path
from rest_framework_simplejwt.views import (
    TokenRefreshView,
    TokenVerifyView,
)

from .views import (
    BotExchangeView,
    BotLinkCodeView,
    ClassArchiveView,
    ClassDetailView,
    MeView,
    PlatformTokenObtainPairView,
    SchoolClassCreateView,
    SchoolDetailView,
    SchoolDirectoryView,
    SchoolListCreateView,
    SchoolTeacherView,
    StudentJoinView,
    StudentRegistrationClassView,
    StudentRegistrationView,
    TeacherApproveView,
    TeacherClassesView,
    TeacherDetailView,
    TeacherListView,
    TeacherRegistrationView,
    TeacherRejectView,
)

urlpatterns = [
    # JWT (кастомная выдача: учителю без утверждения вход закрыт)
    path("token/", PlatformTokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("token/verify/", TokenVerifyView.as_view(), name="token_verify"),
    # Профиль
    path("me/", MeView.as_view(), name="me"),
    # Раздел «Преподаватели»: список, карточка, решения модерации
    path("teachers/", TeacherListView.as_view(), name="teachers"),
    path("teachers/<int:pk>/", TeacherDetailView.as_view(), name="teacher_detail"),
    path("teachers/<int:pk>/approve/", TeacherApproveView.as_view(), name="teacher_approve"),
    path("teachers/<int:pk>/reject/", TeacherRejectView.as_view(), name="teacher_reject"),
    # Раздел «Школы»: список, карточка, закрепление учителей, классы/группы
    path("schools/directory/", SchoolDirectoryView.as_view(), name="school_directory"),
    path("schools/", SchoolListCreateView.as_view(), name="schools"),
    path("schools/<int:pk>/", SchoolDetailView.as_view(), name="school_detail"),
    path(
        "schools/<int:school_id>/teachers/<int:teacher_id>/",
        SchoolTeacherView.as_view(),
        name="school_teacher",
    ),
    path(
        "schools/<int:school_id>/classes/",
        SchoolClassCreateView.as_view(),
        name="school_classes",
    ),
    path("classes/<int:pk>/", ClassDetailView.as_view(), name="class_detail"),
    path("classes/<int:pk>/archive/", ClassArchiveView.as_view(), name="class_archive"),
    # Регистрация учителя (публичная заявка на согласовании)
    path(
        "teacher-registration/",
        TeacherRegistrationView.as_view(),
        name="teacher_registration",
    ),
    # Регистрация учеников: учитель получает ссылку от invite_uuid класса,
    # ученик по ней создаёт учётную запись или подключается к классу
    path("teacher/classes/", TeacherClassesView.as_view(), name="teacher_classes"),
    path(
        "student-registration/class/<uuid:invite_uuid>/",
        StudentRegistrationClassView.as_view(),
        name="student_registration_class",
    ),
    path("student-registration/", StudentRegistrationView.as_view(), name="student_registration"),
    path("student-registration/join/", StudentJoinView.as_view(), name="student_join"),
    # Привязка бота Max
    path("bot/link-code/", BotLinkCodeView.as_view(), name="bot_link_code"),
    path("bot/exchange/", BotExchangeView.as_view(), name="bot_exchange"),
]
