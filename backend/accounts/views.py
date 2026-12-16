"""Auth API and the Admin's user management.

Token transport: the access token goes in the JSON body and the client keeps it in memory.
The refresh token goes only in an httpOnly cookie scoped to /api/auth/ (see accounts/auth.py).
"""

from django.contrib.auth import authenticate
from django.contrib.auth.models import update_last_login
from django.db import transaction
from rest_framework import generics, status
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from accounts import services
from accounts.auth import (
    RequiresCsrfHeader,
    SessionRefreshSerializer,
    clear_login_failures,
    clear_refresh_cookie,
    client_ip,
    count_login_attempt,
    login_limit_exceeded,
    read_refresh_cookie,
    set_refresh_cookie,
    start_session,
    user_for_session,
)
from accounts.models import User
from accounts.permissions import IsAdminRole
from accounts.serializers import (
    AdminCreateUserSerializer,
    AdminEditUserSerializer,
    ChangePasswordSerializer,
    LoginSerializer,
    UserSerializer,
)

BAD_LOGIN = "Invalid email or password."
TOO_MANY_ATTEMPTS = "Too many failed attempts. Try again in 15 minutes."

# For answers that carry a token or a temporary password.
NO_STORE = {"Cache-Control": "no-store"}


class CookieView(APIView):
    """Endpoints that set or read the refresh cookie: they need the CSRF guard header."""

    authentication_classes = []
    permission_classes = [RequiresCsrfHeader]


def _unauthorized(detail):
    response = Response({"detail": detail}, status=status.HTTP_401_UNAUTHORIZED)
    clear_refresh_cookie(response)
    return response


def _too_many_attempts():
    return Response({"detail": TOO_MANY_ATTEMPTS}, status=status.HTTP_429_TOO_MANY_REQUESTS)


def _session_response(user, access, refresh):
    body = {"access": str(access), "user": UserSerializer(user).data}
    response = Response(body, headers=NO_STORE)
    set_refresh_cookie(response, refresh)
    return response


# --- Login, refresh, logout, who am I, change password ---


class LoginView(CookieView):
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        ip = client_ip(request)

        # Counted and checked before the password, so a correct guess after the limit also
        # fails, and parallel requests cannot slip past the limit.
        if login_limit_exceeded(count_login_attempt(ip, email)):
            return _too_many_attempts()

        # ModelBackend returns None for unknown emails, wrong passwords and inactive users, so
        # the answer does not reveal which addresses have an account.
        user = authenticate(request, email=email, password=serializer.validated_data["password"])
        if user is None:
            return Response({"detail": BAD_LOGIN}, status=status.HTTP_401_UNAUTHORIZED)

        clear_login_failures(ip, email)
        refresh = start_session(user)
        update_last_login(None, user)
        return _session_response(user, refresh.access_token, refresh)


class RefreshView(CookieView):
    """Reads the refresh cookie, blacklists it and sets a new one (rotation)."""

    def post(self, request):
        token = read_refresh_cookie(request)
        if not token:
            return _unauthorized("Not logged in.")
        serializer = SessionRefreshSerializer(data={"refresh": token})
        try:
            serializer.is_valid(raise_exception=True)
            data = serializer.validated_data
            user = user_for_session(RefreshToken(data["refresh"]))
        except (TokenError, AuthenticationFailed):
            return _unauthorized("Session expired. Log in again.")
        return _session_response(user, data["access"], data["refresh"])


class LogoutView(CookieView):
    """Ends this browser's session. The access token, which only that page's memory held, is
    not revoked: it expires within 15 minutes."""

    def post(self, request):
        token = read_refresh_cookie(request)
        if token:
            try:
                RefreshToken(token).blacklist()
            except TokenError:  # Already invalid, expired or blacklisted.
                pass
        response = Response(status=status.HTTP_204_NO_CONTENT)
        clear_refresh_cookie(response)
        return response


class MeView(APIView):
    allow_temporary_password = True

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class ChangePasswordView(APIView):
    """Ends every session of the user and answers with a new one for this browser."""

    allow_temporary_password = True

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"user": request.user})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        # A stolen access token must not allow unlimited guesses of the password, so wrong
        # guesses count with the failed logins.
        ip, email = client_ip(request), request.user.email
        if login_limit_exceeded(count_login_attempt(ip, email)):
            return _too_many_attempts()

        with transaction.atomic():
            # Checked on the locked row: the Admin may have reset the password just now.
            user = User.objects.select_for_update().get(pk=request.user.pk)
            if not user.check_password(data["current_password"]):
                return Response(
                    {"current_password": ["The current password is wrong."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            services.set_password_and_end_sessions(user, data["new_password"], temporary=False)

        clear_login_failures(ip, email)
        refresh = start_session(user)
        return _session_response(user, refresh.access_token, refresh)


# --- Admin: user management ---


def _temporary_password_response(user, password, status_code):
    """The only place that shows a temporary password, and only this once."""
    body = {**UserSerializer(user).data, "temporary_password": password}
    return Response(body, status=status_code, headers=NO_STORE)


class UserPagination(PageNumberPagination):
    page_size = 50


class UserListCreateView(generics.ListAPIView):
    """GET: list users (filter by role, mess, is_active). POST: create an account with a
    temporary password. There is no delete: deactivate instead."""

    permission_classes = [IsAdminRole]
    queryset = User.objects.select_related("mess").order_by("id")
    serializer_class = UserSerializer
    filterset_fields = ["role", "mess", "is_active"]
    pagination_class = UserPagination

    def post(self, request):
        serializer = AdminCreateUserSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, password = services.create_user(serializer.validated_data)
        return _temporary_password_response(user, password, status.HTTP_201_CREATED)


class UserDetailView(generics.RetrieveAPIView):
    """GET: one user. PATCH: name, role and mess."""

    permission_classes = [IsAdminRole]
    queryset = User.objects.select_related("mess")
    serializer_class = UserSerializer

    def patch(self, request, pk):
        with services.constraint_errors(), transaction.atomic():
            user = services.lock_user(pk)
            serializer = AdminEditUserSerializer(user, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            services.require_active_mess(serializer.validated_data.get("mess"))
            user = serializer.save()
        return Response(UserSerializer(user).data)


class UserDeactivateView(APIView):
    permission_classes = [IsAdminRole]

    def post(self, request, pk):
        return Response(UserSerializer(services.set_active(pk, False)).data)


class UserActivateView(APIView):
    permission_classes = [IsAdminRole]

    def post(self, request, pk):
        return Response(UserSerializer(services.set_active(pk, True)).data)


class UserResetPasswordView(APIView):
    permission_classes = [IsAdminRole]

    def post(self, request, pk):
        if pk == request.user.pk:
            # It would let a stolen Admin session take the account without the password.
            return Response(
                {"detail": "Use Change password for your own account."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user, password = services.reset_password(pk)
        return _temporary_password_response(user, password, status.HTTP_200_OK)
