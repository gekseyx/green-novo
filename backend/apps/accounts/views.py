import secrets

from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.generics import RetrieveUpdateAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import IsServiceToken

from .models import School, SchoolClass, StudentProfile, User
from .serializers import (
    BotExchangeSerializer,
    BotLinkCodeSerializer,
    StudentRegistrationSerializer,
    TeacherClassSerializer,
    UserSerializer,
)

LINK_CODE_TTL_SECONDS = 600  # 10 минут на привязку
LINK_CODE_CACHE_PREFIX = "accounts:bot-link:"


class MeView(RetrieveUpdateAPIView):
    """GET/PATCH /api/v1/auth/me/ — профиль текущего пользователя."""

    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user


class TeacherClassesView(APIView):
    """
    GET /api/v1/auth/teacher/classes/ — классы, которые учитель может
    предложить ученикам при регистрации:

      - классы, за которыми учитель закреплён ответственным;
      - плюс все классы школы, если учитель — ответственный за школу
        (School.responsible_teacher).

    Только для учителей; ссылка регистрации строится от UUID класса.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        profile = getattr(user, "teacher_profile", None)
        if user.role != User.Role.TEACHER or profile is None:
            return Response(
                {"detail": "Доступно только учителям."},
                status=status.HTTP_403_FORBIDDEN,
            )
        responsible_school = School.objects.filter(
            responsible_teacher=profile, archived_at__isnull=True
        ).first()
        if responsible_school:
            classes = SchoolClass.objects.filter(
                Q(teacher=user) | Q(school=responsible_school),
                archived_at__isnull=True,
            ).distinct()
        else:
            classes = SchoolClass.objects.filter(teacher=user, archived_at__isnull=True)
        serializer = TeacherClassSerializer(classes.select_related("school"), many=True)
        return Response(serializer.data)


class StudentRegistrationClassView(APIView):
    """GET /api/v1/auth/student-registration/class/{uuid}/ — публичные данные класса из ссылки."""

    permission_classes = []  # публичный: ученик ещё не авторизован

    def get(self, request, class_id):
        school_class = (
            SchoolClass.objects.select_related("school")
            .filter(pk=class_id, archived_at__isnull=True)
            .first()
        )
        if school_class is None:
            return Response({"detail": "Ссылка недействительна."}, status=status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "class_id": str(school_class.pk),
                "class_name": school_class.name,
                "school_name": school_class.school.name,
            }
        )


class StudentRegistrationView(APIView):
    """
    POST /api/v1/auth/student-registration/ — создание учётной записи школьника
    по ссылке класса (публичный: ученик ещё не авторизован).

    Генерирует свободный код S0000, привязывает школьника к классу и школе
    класса. При гонке двух регистраций генерация кода может collide
    (см. User.generate_username) — повторяем до 3 раз.
    """

    permission_classes = []

    def post(self, request):
        serializer = StudentRegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        password = serializer.validated_data["password"]
        school_class = serializer.context["school_class"]
        try:
            validate_password(password)
        except DjangoValidationError as exc:
            return Response(
                {"password": exc.messages}, status=status.HTTP_400_BAD_REQUEST
            )

        user = None
        for _ in range(3):
            try:
                with transaction.atomic():
                    username = User.generate_username(User.Role.STUDENT)
                    user = User.objects.create_user(
                        username=username, password=password, role=User.Role.STUDENT
                    )
                    StudentProfile.objects.create(
                        user=user, school=school_class.school, school_class=school_class
                    )
                break
            except IntegrityError:
                continue
        if user is None:
            return Response(
                {"detail": "Не удалось создать учётную запись, попробуйте ещё раз."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return Response(
            {
                "username": user.username,
                "class_name": school_class.name,
                "school_name": school_class.school.name,
            },
            status=status.HTTP_201_CREATED,
        )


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
