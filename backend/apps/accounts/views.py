import secrets

from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.generics import RetrieveUpdateAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import TokenObtainPairView

from core.permissions import IsServiceToken

from .models import (
    ClassMembership,
    School,
    SchoolClass,
    SchoolMembership,
    StudentProfile,
    TeacherProfile,
    User,
)
from .serializers import (
    BotExchangeSerializer,
    BotLinkCodeSerializer,
    ClassCreateSerializer,
    ClassUpdateSerializer,
    JoinClassSerializer,
    RejectReasonSerializer,
    SchoolCreateSerializer,
    SchoolUpdateSerializer,
    StudentRegistrationSerializer,
    TeacherClassSerializer,
    TeacherRegistrationSerializer,
    UserSerializer,
    user_repr,
)

LINK_CODE_TTL_SECONDS = 600  # 10 минут на привязку
LINK_CODE_CACHE_PREFIX = "accounts:bot-link:"


class PlatformTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Выдача JWT с проверкой модерации: учителю без утверждения вход закрыт."""

    default_error_messages = {
        "pending": "Учётная запись ещё не утверждена модератором.",
        "rejected": "Учётная запись отклонена модератором.",
    }

    def validate(self, attrs):
        data = super().validate(attrs)
        if self.user.role == User.Role.TEACHER and not self.user.is_approved:
            code = "rejected" if self.user.is_rejected else "pending"
            raise AuthenticationFailed(self.default_error_messages[code], code=code)
        return data


class PlatformTokenObtainPairView(TokenObtainPairView):
    serializer_class = PlatformTokenObtainPairSerializer


class MeView(RetrieveUpdateAPIView):
    """GET/PATCH /api/v1/auth/me/ — профиль текущего пользователя."""

    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user


# --- Разделы «Преподаватели» и «Школы»: доступ и представление объектов ---


def _responsible_school_ids(user: User) -> set:
    """Школы, за которыми учитель закреплён как ответственный."""
    profile = getattr(user, "teacher_profile", None)
    if user.role != User.Role.TEACHER or profile is None:
        return set()
    return set(
        School.objects.filter(
            responsible_teacher=profile, archived_at__isnull=True
        ).values_list("id", flat=True)
    )


def _member_school_ids(user: User) -> set:
    """Школы, за которыми учитель закреплён (SchoolMembership)."""
    profile = getattr(user, "teacher_profile", None)
    if profile is None:
        return set()
    return set(
        SchoolMembership.objects.filter(
            teacher=profile, archived_at__isnull=True
        ).values_list("school_id", flat=True)
    )


def _can_moderate(viewer: User, candidate: User) -> bool:
    """Решение по учителю принимает администратор или ответственный учитель школы кандидата."""
    if viewer.pk == candidate.pk:
        return False
    if viewer.role == User.Role.ADMIN:
        return True
    if viewer.role != User.Role.TEACHER or not viewer.is_approved:
        return False
    return bool(_responsible_school_ids(viewer) & _member_school_ids(candidate))


def _can_edit_school(user: User, school: School) -> bool:
    """Школу (название, классы, закрепление учителей) ведут администратор и ответственный."""
    if user.role == User.Role.ADMIN:
        return True
    return school.id in _responsible_school_ids(user)


def _active_teacher(pk) -> User | None:
    return (
        User.objects.filter(
            pk=pk, role=User.Role.TEACHER, archived_at__isnull=True, teacher_profile__isnull=False
        )
        .select_related("teacher_profile")
        .first()
    )


def _teacher_to_dict(candidate: User, viewer: User) -> dict:
    """Карточка учителя для раздела «Преподаватели»."""
    schools = list(
        School.objects.filter(
            teacher_memberships__teacher=candidate.teacher_profile,
            teacher_memberships__archived_at__isnull=True,
            archived_at__isnull=True,
        ).order_by("name")
    )
    classes = SchoolClass.objects.filter(
        teacher=candidate, archived_at__isnull=True
    ).select_related("school").order_by("school__name", "name")
    decision = None
    if candidate.is_approved:
        decision = {
            "outcome": "approved",
            "at": candidate.approved_at,
            "by": user_repr(candidate.approved_by),
        }
    elif candidate.is_rejected:
        decision = {
            "outcome": "rejected",
            "at": candidate.rejected_at,
            "by": user_repr(candidate.rejected_by),
            "reason": candidate.rejection_reason or None,
        }
    return {
        "id": candidate.pk,
        "username": candidate.username,
        "first_name": candidate.first_name,
        "last_name": candidate.last_name,
        "email": candidate.email,
        "moderation_status": candidate.moderation_status,
        "email_verified": candidate.is_email_verified,
        "date_joined": candidate.date_joined,
        "schools": [{"id": str(s.id), "name": s.name} for s in schools],
        "classes": [{"id": str(c.id), "name": c.name, "school": c.school.name} for c in classes],
        "decision": decision,
        "can_moderate": _can_moderate(viewer, candidate),
    }


class TeacherListView(APIView):
    """
    GET /api/v1/auth/teachers/ — список учителей (раздел «Преподаватели»).

    Доступ: администратор — все; ответственный учитель — учителя своих школ;
    остальные — 403. Параметры: ?status=pending|approved|rejected, ?search=
    (код, ФИО, email), ?scope=all — все учителя платформы (поиск кандидата
    для закрепления за школой; администраторам и ответственным учителям).
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        viewer = request.user
        queryset = User.objects.filter(
            role=User.Role.TEACHER, archived_at__isnull=True, teacher_profile__isnull=False
        )
        if viewer.role == User.Role.ADMIN:
            pass
        elif (
            viewer.role == User.Role.TEACHER
            and viewer.is_approved
            and _responsible_school_ids(viewer)
        ):
            if request.query_params.get("scope") == "all":
                pass  # ответственному нужен поиск по всем учителям (закрепление за школой)
            else:
                queryset = queryset.filter(
                    teacher_profile__school_memberships__school_id__in=_responsible_school_ids(
                        viewer
                    ),
                    teacher_profile__school_memberships__archived_at__isnull=True,
                )
        else:
            return Response(
                {"detail": "Раздел доступен администраторам и ответственным учителям."},
                status=status.HTTP_403_FORBIDDEN,
            )
        status_filter = request.query_params.get("status")
        if status_filter == User.ModerationStatus.PENDING:
            queryset = queryset.filter(approved_at__isnull=True, rejected_at__isnull=True)
        elif status_filter == User.ModerationStatus.APPROVED:
            queryset = queryset.filter(approved_at__isnull=False)
        elif status_filter == User.ModerationStatus.REJECTED:
            queryset = queryset.filter(rejected_at__isnull=False)
        search = request.query_params.get("search")
        if search:
            queryset = queryset.filter(
                Q(username__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(email__icontains=search)
            )
        teachers = queryset.distinct().order_by("username")
        return Response([_teacher_to_dict(t, viewer) for t in teachers])


class TeacherDetailView(APIView):
    """GET /api/v1/auth/teachers/{id}/ — карточка учителя."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        viewer = request.user
        candidate = _active_teacher(pk)
        if candidate is None:
            return Response({"detail": "Учитель не найден."}, status=status.HTTP_404_NOT_FOUND)
        if viewer.role != User.Role.ADMIN and not (
            viewer.role == User.Role.TEACHER
            and viewer.is_approved
            and _responsible_school_ids(viewer) & _member_school_ids(candidate)
        ):
            return Response(
                {"detail": "Раздел доступен администраторам и ответственным учителям."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response(_teacher_to_dict(candidate, viewer))


class TeacherModerationMixin:
    """Общая проверка доступа и поиск кандидата для действий модерации."""

    def get_candidate(self, request, pk):
        candidate = _active_teacher(pk)
        if candidate is None:
            return None, Response(
                {"detail": "Учитель не найден."}, status=status.HTTP_404_NOT_FOUND
            )
        if not _can_moderate(request.user, candidate):
            return None, Response(
                {
                    "detail": "Решение может принять администратор или ответственный "
                    "учитель школы, за которой учитель закреплён."
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        return candidate, None


class TeacherApproveView(TeacherModerationMixin, APIView):
    """POST /api/v1/auth/teachers/{id}/approve/ — утвердить учителя."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        candidate, error = self.get_candidate(request, pk)
        if error is not None:
            return error
        if candidate.moderation_status == User.ModerationStatus.APPROVED:
            return Response({"detail": "Решение уже принято."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            candidate.approve(request.user)
        except DjangoValidationError as exc:
            return Response(
                {"detail": " ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(_teacher_to_dict(candidate, request.user))


class TeacherRejectView(TeacherModerationMixin, APIView):
    """POST /api/v1/auth/teachers/{id}/reject/ — отклонить учителя ({reason?})."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        candidate, error = self.get_candidate(request, pk)
        if error is not None:
            return error
        if candidate.moderation_status == User.ModerationStatus.REJECTED:
            return Response({"detail": "Решение уже принято."}, status=status.HTTP_400_BAD_REQUEST)
        serializer = RejectReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            candidate.reject(request.user, serializer.validated_data["reason"])
        except DjangoValidationError as exc:
            return Response(
                {"detail": " ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(_teacher_to_dict(candidate, request.user))


# --- Школы и классы/группы ---


def _display_name(user: User) -> str | None:
    """ФИО для отображения: «Фамилия Имя» или None, если не заполнено."""
    name = f"{user.last_name} {user.first_name}".strip()
    return name or None


def _responsible_repr(school: School) -> dict | None:
    profile = school.responsible_teacher
    if profile is None:
        return None
    return user_repr(profile.user)


def _school_to_dict(school: School, viewer: User) -> dict:
    return {
        "id": str(school.id),
        "name": school.name,
        "responsible": _responsible_repr(school),
        "teachers_count": SchoolMembership.objects.filter(
            school=school, archived_at__isnull=True
        ).count(),
        "classes_count": SchoolClass.objects.filter(
            school=school, archived_at__isnull=True
        ).count(),
        "can_edit": _can_edit_school(viewer, school),
    }


def _get_active_school(pk) -> School | None:
    return School.objects.filter(pk=pk, archived_at__isnull=True).first()


class SchoolDirectoryView(APIView):
    """GET /api/v1/auth/schools/directory/ — публичный список школ (для заявки учителя)."""

    permission_classes = []  # публичный: школа выбирается при регистрации учителя

    def get(self, request):
        schools = School.objects.filter(archived_at__isnull=True).order_by("name")
        return Response([{"id": str(s.id), "name": s.name} for s in schools])


class SchoolListCreateView(APIView):
    """
    GET /api/v1/auth/schools/ — список школ (раздел «Школы»):
    администратор — все, учитель — свои школы. POST — создание школы
    (только администратор).
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        viewer = request.user
        queryset = School.objects.filter(archived_at__isnull=True)
        if viewer.role == User.Role.ADMIN:
            pass
        elif viewer.role == User.Role.TEACHER:
            queryset = queryset.filter(id__in=_member_school_ids(viewer))
        else:
            return Response(
                {"detail": "Раздел доступен администраторам и учителям."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response([_school_to_dict(s, viewer) for s in queryset.order_by("name")])

    def post(self, request):
        if request.user.role != User.Role.ADMIN:
            return Response(
                {"detail": "Школу создаёт администратор."}, status=status.HTTP_403_FORBIDDEN
            )
        serializer = SchoolCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            school = School.objects.create(name=serializer.validated_data["name"])
        except IntegrityError:
            return Response(
                {"name": ["Школа с таким названием уже существует."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(_school_to_dict(school, request.user), status=status.HTTP_201_CREATED)


class SchoolDetailView(APIView):
    """
    GET /api/v1/auth/schools/{id}/ — карточка школы: название, ответственный
    учитель, закреплённые учителя, классы/группы. Учитель без полномочий
    ответственного видит карточку только для чтения и только свои классы.

    PATCH /api/v1/auth/schools/{id}/ — название (администратор и ответственный),
    ответственный учитель (только администратор).
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        viewer = request.user
        school = _get_active_school(pk)
        if school is None:
            return Response({"detail": "Школа не найдена."}, status=status.HTTP_404_NOT_FOUND)
        if viewer.role != User.Role.ADMIN and school.id not in _member_school_ids(viewer):
            return Response(
                {"detail": "Нет доступа к школе."}, status=status.HTTP_403_FORBIDDEN
            )
        can_edit = _can_edit_school(viewer, school)
        classes = (
            school.classes.filter(archived_at__isnull=True)
            if can_edit
            else school.classes.filter(archived_at__isnull=True, teacher=viewer)
        )
        memberships = (
            SchoolMembership.objects.filter(school=school, archived_at__isnull=True)
            .select_related("teacher__user")
            .order_by("teacher__user__username")
        )
        return Response(
            {
                "id": str(school.id),
                "name": school.name,
                "responsible": _responsible_repr(school),
                "can_edit": can_edit,
                "can_manage_responsible": viewer.role == User.Role.ADMIN,
                "teachers": [
                    {
                        "user_id": m.teacher.user_id,
                        "username": m.teacher.user.username,
                        "name": _display_name(m.teacher.user),
                        "moderation_status": m.teacher.user.moderation_status,
                        "is_responsible": school.responsible_teacher_id == m.teacher_id,
                    }
                    for m in memberships
                ],
                "classes": [
                    {
                        "id": str(c.id),
                        "invite_uuid": str(c.invite_uuid),
                        "name": c.name,
                        "teacher": user_repr(c.teacher),
                        "can_edit": can_edit,
                        "can_invite": can_edit or c.teacher_id == viewer.id,
                    }
                    for c in classes
                ],
            }
        )

    def patch(self, request, pk):
        school = _get_active_school(pk)
        if school is None:
            return Response({"detail": "Школа не найдена."}, status=status.HTTP_404_NOT_FOUND)
        serializer = SchoolUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        if "responsible_teacher_id" in data and request.user.role != User.Role.ADMIN:
            return Response(
                {"detail": "Ответственного учителя назначает администратор."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if "name" in data and not _can_edit_school(request.user, school):
            return Response(
                {"detail": "Название школы меняют администратор и ответственный учитель."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if not data:
            return Response(
                {"detail": "Нет полей для изменения."}, status=status.HTTP_400_BAD_REQUEST
            )
        new_name = data.get("name")
        name_taken = (
            new_name is not None
            and School.objects.filter(name=new_name).exclude(pk=school.pk).exists()
        )
        if name_taken:
            return Response(
                {"name": ["Школа с таким названием уже существует."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if "responsible_teacher_id" in data:
            profile = TeacherProfile.objects.filter(user_id=data["responsible_teacher_id"]).first()
            if profile is None:
                return Response(
                    {"responsible_teacher_id": ["Учитель не найден."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            school.responsible_teacher = profile
            try:
                school.clean()
            except DjangoValidationError as exc:
                # ключ ошибки приводим к имени поля API
                return Response(
                    {"responsible_teacher_id": exc.messages}, status=status.HTTP_400_BAD_REQUEST
                )
        if new_name is not None:
            school.name = new_name
        school.save()
        return Response(
            {
                "id": str(school.id),
                "name": school.name,
                "responsible": _responsible_repr(school),
            }
        )


class SchoolTeacherView(APIView):
    """
    POST /api/v1/auth/schools/{id}/teachers/{teacher_id}/ — закрепить учителя
    за школой. DELETE — открепить (запись уходит в архив).
    Доступ: администратор и ответственный учитель школы.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request, school_id, teacher_id):
        school = _get_active_school(school_id)
        if school is None:
            return Response({"detail": "Школа не найдена."}, status=status.HTTP_404_NOT_FOUND)
        if not _can_edit_school(request.user, school):
            return Response(
                {"detail": "Учителей закрепляют администратор и ответственный учитель школы."},
                status=status.HTTP_403_FORBIDDEN,
            )
        teacher = _active_teacher(teacher_id)
        if teacher is None:
            return Response({"detail": "Учитель не найден."}, status=status.HTTP_404_NOT_FOUND)
        profile, _ = TeacherProfile.objects.get_or_create(user=teacher)
        membership = SchoolMembership.objects.filter(teacher=profile, school=school).first()
        if membership is not None and not membership.is_archived:
            return Response(
                {"detail": "Учитель уже закреплён за этой школой."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if membership is not None:
            membership.restore()  # повторное закрепление восстанавливает архивную запись
        else:
            SchoolMembership.objects.create(teacher=profile, school=school)
        return Response(
            {"status": "attached", "teacher": user_repr(teacher)},
            status=status.HTTP_201_CREATED,
        )

    def delete(self, request, school_id, teacher_id):
        school = _get_active_school(school_id)
        if school is None:
            return Response({"detail": "Школа не найдена."}, status=status.HTTP_404_NOT_FOUND)
        if not _can_edit_school(request.user, school):
            return Response(
                {"detail": "Учителей открепляют администратор и ответственный учитель школы."},
                status=status.HTTP_403_FORBIDDEN,
            )
        membership = (
            SchoolMembership.objects.filter(
                school=school, teacher__user_id=teacher_id, archived_at__isnull=True
            )
            .select_related("teacher__user")
            .first()
        )
        if membership is None:
            return Response(
                {"detail": "Учитель не закреплён за этой школой."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if school.responsible_teacher_id == membership.teacher_id:
            return Response(
                {
                    "detail": "Нельзя открепить ответственного учителя школы — "
                    "сначала назначьте другого."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        if SchoolClass.objects.filter(
            school=school, teacher=membership.teacher.user, archived_at__isnull=True
        ).exists():
            return Response(
                {
                    "detail": "Учитель отвечает за классы этой школы — "
                    "сначала назначьте других ответственных."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        membership.archive()
        return Response({"status": "detached"})


def _validate_class_teacher(teacher_id, school: School):
    """Проверка учителя класса: закреплён за школой и утверждён. Возвращает (учитель, ошибка)."""
    if teacher_id is None:
        return None, None
    teacher = User.objects.filter(
        pk=teacher_id, role=User.Role.TEACHER, archived_at__isnull=True
    ).first()
    if teacher is None:
        return None, {"teacher_id": ["Учитель не найден."]}
    probe = SchoolClass(school=school, teacher=teacher)
    try:
        probe.clean()  # правила «закреплён за школой» и «утверждён» — в clean()
    except DjangoValidationError as exc:
        # ключ ошибки приводим к имени поля API
        return None, {"teacher_id": exc.messages}
    return teacher, None


class SchoolClassCreateView(APIView):
    """POST /api/v1/auth/schools/{id}/classes/ — добавить класс/группу ({name, teacher_id?})."""

    permission_classes = [IsAuthenticated]

    def post(self, request, school_id):
        school = _get_active_school(school_id)
        if school is None:
            return Response({"detail": "Школа не найдена."}, status=status.HTTP_404_NOT_FOUND)
        if not _can_edit_school(request.user, school):
            return Response(
                {"detail": "Классы добавляют администратор и ответственный учитель школы."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = ClassCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        name = serializer.validated_data["name"]
        if SchoolClass.objects.filter(school=school, name=name, archived_at__isnull=True).exists():
            return Response(
                {"name": ["Класс с таким названием уже есть в школе."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        teacher, error = _validate_class_teacher(
            serializer.validated_data.get("teacher_id"), school
        )
        if error is not None:
            return Response(error, status=status.HTTP_400_BAD_REQUEST)
        school_class = SchoolClass.objects.create(school=school, name=name, teacher=teacher)
        return Response(
            {"id": str(school_class.id), "name": school_class.name, "teacher": user_repr(teacher)},
            status=status.HTTP_201_CREATED,
        )


def _get_active_class(pk) -> SchoolClass | None:
    return (
        SchoolClass.objects.filter(pk=pk, archived_at__isnull=True)
        .select_related("school")
        .first()
    )


class ClassDetailView(APIView):
    """
    PATCH /api/v1/auth/classes/{id}/ — название и ответственный учитель
    класса (teacher_id=null снимает). Доступ: администратор и ответственный
    учитель школы.
    """

    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):
        school_class = _get_active_class(pk)
        if school_class is None:
            return Response({"detail": "Класс не найден."}, status=status.HTTP_404_NOT_FOUND)
        if not _can_edit_school(request.user, school_class.school):
            return Response(
                {"detail": "Классы редактируют администратор и ответственный учитель школы."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = ClassUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        if not data:
            return Response(
                {"detail": "Нет полей для изменения."}, status=status.HTTP_400_BAD_REQUEST
            )
        new_name = data.get("name")
        if (
            new_name is not None
            and SchoolClass.objects.filter(
                school=school_class.school, name=new_name, archived_at__isnull=True
            )
            .exclude(pk=school_class.pk)
            .exists()
        ):
            return Response(
                {"name": ["Класс с таким названием уже есть в школе."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if "teacher_id" in data:
            teacher, error = _validate_class_teacher(data["teacher_id"], school_class.school)
            if error is not None:
                return Response(error, status=status.HTTP_400_BAD_REQUEST)
            school_class.teacher = teacher
        if new_name is not None:
            school_class.name = new_name
        school_class.save()
        return Response(
            {
                "id": str(school_class.id),
                "name": school_class.name,
                "teacher": user_repr(school_class.teacher),
            }
        )


class ClassArchiveView(APIView):
    """POST /api/v1/auth/classes/{id}/archive/ — перенести класс/группу в архив."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        school_class = _get_active_class(pk)
        if school_class is None:
            return Response({"detail": "Класс не найден."}, status=status.HTTP_404_NOT_FOUND)
        if not _can_edit_school(request.user, school_class.school):
            return Response(
                {"detail": "Классы архивируют администратор и ответственный учитель школы."},
                status=status.HTTP_403_FORBIDDEN,
            )
        school_class.archive()
        return Response({"status": "archived", "id": str(school_class.id)})


class TeacherRegistrationView(APIView):
    """
    POST /api/v1/auth/teacher-registration/ — заявка учителя (публичная).

    Учётная запись создаётся «на согласовании»: решение — администратор или
    ответственный учитель выбранной школы. Отправка почты не настроена,
    подтверждение email — отдельная задача.
    """

    permission_classes = []

    def post(self, request):
        serializer = TeacherRegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        school = serializer.context["school"]
        try:
            validate_password(data["password"])
        except DjangoValidationError as exc:
            return Response({"password": exc.messages}, status=status.HTTP_400_BAD_REQUEST)
        user = None
        for _ in range(3):
            try:
                with transaction.atomic():
                    username = User.generate_username(User.Role.TEACHER)
                    user = User.objects.create_user(
                        username=username,
                        password=data["password"],
                        email=data["email"],
                        first_name=data["first_name"],
                        last_name=data["last_name"],
                        role=User.Role.TEACHER,
                    )
                    profile = TeacherProfile.objects.create(user=user)
                    SchoolMembership.objects.create(teacher=profile, school=school)
                break
            except IntegrityError:
                user = None
                continue
        if user is None:
            return Response(
                {"detail": "Не удалось создать учётную запись, попробуйте ещё раз."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return Response(
            {
                "username": user.username,
                "school_name": school.name,
                "moderation_status": user.moderation_status,
            },
            status=status.HTTP_201_CREATED,
        )


class TeacherClassesView(APIView):
    """
    GET /api/v1/auth/teacher/classes/ — классы, которые учитель может
    предложить ученикам при регистрации:

      - классы, за которыми учитель закреплён ответственным;
      - плюс все классы школ, за которыми учитель закреплён как ответственный
        (School.responsible_teacher).

    Только для утверждённых учителей; ссылка регистрации строится от UUID класса.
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
        if not user.is_approved:
            return Response(
                {"detail": "Учётная запись ещё не утверждена модератором."},
                status=status.HTTP_403_FORBIDDEN,
            )
        responsible_schools = School.objects.filter(
            responsible_teacher=profile, archived_at__isnull=True
        )
        if responsible_schools.exists():
            classes = SchoolClass.objects.filter(
                Q(teacher=user) | Q(school__in=responsible_schools),
                archived_at__isnull=True,
            ).distinct()
        else:
            classes = SchoolClass.objects.filter(teacher=user, archived_at__isnull=True)
        serializer = TeacherClassSerializer(classes.select_related("school"), many=True)
        return Response(serializer.data)


class StudentRegistrationClassView(APIView):
    """
    GET /api/v1/auth/student-registration/class/{invite_uuid}/ —
    публичные данные класса из ссылки.
    """

    permission_classes = []  # публичный: ученик ещё не авторизован

    def get(self, request, invite_uuid):
        school_class = (
            SchoolClass.objects.select_related("school")
            .filter(invite_uuid=invite_uuid, archived_at__isnull=True)
            .first()
        )
        if school_class is None:
            return Response({"detail": "Ссылка недействительна."}, status=status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "invite_uuid": str(school_class.invite_uuid),
                "class_name": school_class.name,
                "school_name": school_class.school.name,
            }
        )


class StudentRegistrationView(APIView):
    """
    POST /api/v1/auth/student-registration/ — создание учётной записи школьника
    по ссылке класса (публичный: ученик ещё не авторизован).

    Генерирует свободный код S0000 и создаёт первую привязку к классу
    (ClassMembership). При гонке двух регистраций генерация кода может collide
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
                    student_profile = StudentProfile.objects.create(user=user)
                    ClassMembership.objects.create(
                        student=student_profile, school_class=school_class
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


class StudentJoinView(APIView):
    """
    POST /api/v1/auth/student-registration/join/ — подключение авторизованного
    ученика к классу по ссылке ({invite_uuid}). Ученик может состоять в
    нескольких классах/группах; прежняя архивная привязка восстанавливается.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        if request.user.role != User.Role.STUDENT:
            return Response(
                {"detail": "Ссылка предназначена для учеников."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = JoinClassSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        school_class = (
            SchoolClass.objects.select_related("school")
            .filter(
                invite_uuid=serializer.validated_data["invite_uuid"],
                archived_at__isnull=True,
            )
            .first()
        )
        if school_class is None:
            return Response({"detail": "Ссылка недействительна."}, status=status.HTTP_404_NOT_FOUND)
        profile, _ = StudentProfile.objects.get_or_create(user=request.user)
        membership = ClassMembership.objects.filter(
            student=profile, school_class=school_class
        ).first()
        if membership is not None and not membership.is_archived:
            joined = "already"
        else:
            if membership is not None:
                membership.restore()
            else:
                ClassMembership.objects.create(student=profile, school_class=school_class)
            joined = "joined"
        return Response(
            {
                "status": joined,
                "invite_uuid": str(school_class.invite_uuid),
                "class_name": school_class.name,
                "school_name": school_class.school.name,
            }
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
