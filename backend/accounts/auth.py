"""Auth building blocks: sessions, refresh cookie, CSRF guard, login rate limit.

Adapted from College Helpdesk. New here: the session version, which ends access tokens
before they expire, and the forced password change.

REST_FRAMEWORK loads `SessionJWTAuthentication` while `rest_framework.views` is importing, so
this module must not import `rest_framework.views`.
"""

import hashlib

from django.conf import settings
from django.core.cache import cache
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework.permissions import BasePermission
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings as jwt_settings
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import User

# --- Sessions ---

# Copied from the refresh token to its access tokens and kept when the refresh token rotates.
SESSION_CLAIM = "session_version"


def start_session(user):
    """A new refresh token for `user`; its `access_token` belongs to the same session.

    Pass the user object whose password was checked. If a password reset or deactivation
    commits in between, the object still has the old version and the token is dead on arrival.
    """
    refresh = RefreshToken.for_user(user)
    refresh[SESSION_CLAIM] = user.session_version
    return refresh


def user_for_session(token):
    """The active user behind a verified token, or 401 if that session was ended."""
    user = (
        User.objects.select_related("mess").filter(pk=token.get(jwt_settings.USER_ID_CLAIM)).first()
    )
    if user is None or not user.is_active or token.get(SESSION_CLAIM) != user.session_version:
        raise AuthenticationFailed("Session expired. Log in again.", code="session_ended")
    return user


class SessionRefreshSerializer(TokenRefreshSerializer):
    """SimpleJWT's refresh and rotation, only for a session that was not ended."""

    def validate(self, attrs):
        user_for_session(self.token_class(attrs["refresh"]))
        return super().validate(attrs)


class SessionJWTAuthentication(JWTAuthentication):
    """The API's authentication: an access token of a live session.

    It also holds the forced password change. The check is here and not in a permission class,
    because a view that sets its own `permission_classes` would drop it without any error. A
    view opts out with `allow_temporary_password = True`.
    """

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is not None and result[0].must_change_password:
            view = (request.parser_context or {}).get("view")
            if not getattr(view, "allow_temporary_password", False):
                raise PermissionDenied(
                    {
                        "detail": "Change your temporary password first.",
                        "code": "password_change_required",
                    }
                )
        return result

    def get_user(self, validated_token):
        return user_for_session(validated_token)


# --- Refresh token cookie ---


def set_refresh_cookie(response, refresh_token):
    response.set_cookie(
        settings.REFRESH_COOKIE_NAME,
        str(refresh_token),
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        path=settings.REFRESH_COOKIE_PATH,
        secure=settings.REFRESH_COOKIE_SECURE,
        httponly=True,
        samesite="Strict",
    )


def clear_refresh_cookie(response):
    response.delete_cookie(
        settings.REFRESH_COOKIE_NAME,
        path=settings.REFRESH_COOKIE_PATH,
        samesite="Strict",
    )


def read_refresh_cookie(request):
    return request.COOKIES.get(settings.REFRESH_COOKIE_NAME)


# --- CSRF guard ---


class RequiresCsrfHeader(BasePermission):
    """CSRF defence for endpoints that act on the refresh cookie (login, refresh, logout).

    A cross-site HTML form cannot set custom headers. A cross-site `fetch` with a custom
    header needs a CORS preflight, which this API never approves (it sends no CORS headers).
    So a request carrying this header comes from our own origin. SameSite=Strict on the
    cookie is the second layer.
    """

    message = "Missing CSRF guard header."

    def has_permission(self, request, view):
        header = request.headers.get(settings.CSRF_GUARD_HEADER)
        return header == settings.CSRF_GUARD_VALUE


# --- Login rate limit ---


def _login_key(ip, email):
    raw = f"{ip}|{email.strip().lower()}".encode()
    return "login-fail:" + hashlib.sha256(raw).hexdigest()


def client_ip(request):
    """The address the login limit counts.

    With NUM_PROXIES = 0 this is REMOTE_ADDR. Behind N trusted proxies REMOTE_ADDR is the
    last proxy, and each proxy appends the address it saw to X-Forwarded-For, so the client
    is the Nth entry from the right. Entries further left come from the client and are never
    used.
    """
    remote = request.META.get("REMOTE_ADDR", "")
    hops = settings.NUM_PROXIES
    if hops < 1:
        return remote
    addresses = [a.strip() for a in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")]
    if len(addresses) < hops:  # It did not come through every proxy.
        return remote
    return addresses[-hops] or remote


def count_login_attempt(ip, email):
    """Count this attempt before the password is checked and return the new count.

    Counting first (one atomic increment) means parallel requests cannot all read a count
    below the limit and then each get a guess. A successful login clears the count, so it
    holds the failures in a row plus the current attempt.
    """
    key = _login_key(ip, email)
    # The window starts at the first attempt and is not extended by later ones.
    cache.add(key, 0, timeout=settings.LOGIN_FAILURE_WINDOW_SECONDS)
    try:
        return cache.incr(key)
    except ValueError:  # Expired between add() and incr().
        cache.set(key, 1, timeout=settings.LOGIN_FAILURE_WINDOW_SECONDS)
        return 1


def login_limit_exceeded(attempts):
    return attempts > settings.LOGIN_FAILURE_LIMIT


def clear_login_failures(ip, email):
    cache.delete(_login_key(ip, email))
