"""Forced password change, changing the password, and what ends a user's sessions."""

import pytest
from django.urls import get_resolver, reverse
from rest_framework.test import APIClient

from accounts import views
from accounts.models import User
from accounts.tests.helpers import (
    CHANGE_PASSWORD,
    COOKIE,
    CSRF,
    LOGOUT,
    ME,
    NEW_PASSWORD,
    PASSWORD,
    USERS,
    bearer,
    change_password,
    login,
    refresh,
    use_access_token,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def temporary(admin_user):
    """An Admin, the role with the most access, who still has a temporary password."""
    admin_user.must_change_password = True
    admin_user.save()
    return admin_user


# --- Forced password change ---

# Every other route must refuse a user with a temporary password. `health` is public: it has
# no login and no user data.
OPEN_WITH_TEMPORARY_PASSWORD = {"login", "refresh", "logout", "me", "change-password", "health"}


def api_route_names(patterns=None):
    """The names of all API routes, so routes of later stages are covered too."""
    for pattern in get_resolver().url_patterns if patterns is None else patterns:
        if hasattr(pattern, "url_patterns"):
            yield from api_route_names(pattern.url_patterns)
        elif pattern.name != "spa":
            yield pattern.name, pattern.pattern.converters


def test_a_temporary_password_opens_nothing_but_the_password_change(api, temporary):
    bearer(api, temporary)
    checked = []

    for name, converters in api_route_names():
        assert name, "Give every route a name, so that this test can reach it."
        if name in OPEN_WITH_TEMPORARY_PASSWORD:
            continue
        url = reverse(name, kwargs={key: temporary.pk for key in converters})
        for method in ("get", "post", "put", "patch", "delete"):
            response = getattr(api, method)(url, {}, format="json")
            assert response.status_code == 403, (method, url)
            assert response.json()["code"] == "password_change_required", (method, url)
        checked.append(name)

    assert {"user-list", "user-detail", "user-reset-password"} <= set(checked)


def test_a_view_with_its_own_permissions_still_refuses_a_temporary_password(
    api, temporary, monkeypatch
):
    monkeypatch.setattr(views.UserListCreateView, "permission_classes", [])
    bearer(api, temporary)

    assert api.get(USERS).status_code == 403


def test_who_am_i_refresh_and_logout_work_with_a_temporary_password(api, temporary):
    response = bearer(api, temporary)
    assert response.json()["user"]["must_change_password"] is True

    assert api.get(ME).json()["must_change_password"] is True
    assert refresh(api).status_code == 200
    assert api.post(LOGOUT, format="json", **CSRF).status_code == 204


def test_changing_the_temporary_password_opens_the_api(api, temporary):
    bearer(api, temporary)

    response = change_password(api)

    assert response.status_code == 200
    assert response["Cache-Control"] == "no-store"
    assert response.json()["user"]["must_change_password"] is False
    use_access_token(api, response.json()["access"])
    assert api.get(USERS).status_code == 200
    temporary.refresh_from_db()
    assert temporary.check_password(NEW_PASSWORD)


# --- Change password: rules ---


def test_change_password_needs_a_login(api):
    assert change_password(api).status_code == 401


def test_change_password_needs_the_current_password(api, admin_user):
    bearer(api, admin_user)

    response = change_password(api, current="wrong-password")

    # Not 401: the frontend reads 401 as "session expired".
    assert response.status_code == 400
    assert "current_password" in response.json()
    admin_user.refresh_from_db()
    assert admin_user.check_password(PASSWORD)


@pytest.mark.parametrize("new", ["short1!", "password123", "8461937205", PASSWORD, ""])
def test_weak_or_unchanged_new_passwords_are_rejected(api, temporary, new):
    bearer(api, temporary)

    response = change_password(api, new=new)

    assert response.status_code == 400
    assert "new_password" in response.json()
    temporary.refresh_from_db()
    assert temporary.must_change_password


def test_a_password_like_the_users_email_is_rejected(api, mess_manager):
    User.objects.filter(pk=mess_manager.pk).update(email="rahul.sharma@nitsri.ac.in")
    mess_manager.refresh_from_db()
    bearer(api, mess_manager)

    response = change_password(api, new="rahul.sharma@nitsri")

    assert response.status_code == 400
    assert "too similar" in response.json()["new_password"][0]


def test_wrong_current_passwords_are_limited_like_logins(api, admin_user):
    bearer(api, admin_user)
    for _ in range(5):
        assert change_password(api, current="wrong-password").status_code == 400

    assert change_password(api).status_code == 429
    assert login(APIClient(), admin_user.email).status_code == 429


def test_change_password_cannot_set_other_fields(api, mess_manager):
    bearer(api, mess_manager)

    body = {"current_password": PASSWORD, "new_password": NEW_PASSWORD, "role": "ADMIN"}
    assert api.post(CHANGE_PASSWORD, body, format="json").status_code == 200

    mess_manager.refresh_from_db()
    assert mess_manager.role == User.Role.MESS_MANAGER


# --- What ends a session: both kinds of token stop at once ---


class Session:
    """One browser's copy of the tokens, which somebody may have stolen."""

    def __init__(self, user, password=PASSWORD):
        response = login(APIClient(), user.email, password)
        self.access = response.json()["access"]
        self.cookie = response.cookies[COOKIE].value

    def works(self):
        client = APIClient()
        client.cookies[COOKIE] = self.cookie
        refreshed = refresh(client).status_code
        use_access_token(client, self.access)
        called = client.get(ME).status_code
        assert (refreshed, called) in [(200, 200), (401, 401)]
        return called == 200


def test_a_live_session_works(store_manager):
    assert Session(store_manager).works()


def test_password_change_ends_all_old_sessions_and_starts_a_new_one(api, store_manager):
    other_browser = Session(store_manager)
    old_access = bearer(api, store_manager).json()["access"]

    response = change_password(api)

    assert not other_browser.works()
    use_access_token(api, old_access)
    assert api.get(ME).status_code == 401
    use_access_token(api, response.json()["access"])
    assert api.get(ME).status_code == 200
    assert refresh(api).status_code == 200  # The cookie of the new session.


def test_password_reset_ends_all_sessions(api, admin_user, store_manager):
    session = Session(store_manager)
    bearer(api, admin_user)

    assert api.post(f"{USERS}{store_manager.pk}/reset-password/").status_code == 200

    assert not session.works()


def test_deactivation_ends_all_sessions_and_reactivation_does_not_revive_them(
    api, admin_user, store_manager
):
    session = Session(store_manager)
    bearer(api, admin_user)

    assert api.post(f"{USERS}{store_manager.pk}/deactivate/").status_code == 200
    assert not session.works()

    assert api.post(f"{USERS}{store_manager.pk}/activate/").status_code == 200
    assert not session.works()
    assert Session(store_manager).works()


def test_other_users_keep_their_sessions(api, admin_user, store_manager, mess_manager):
    session = Session(mess_manager)
    bearer(api, admin_user)

    api.post(f"{USERS}{store_manager.pk}/deactivate/")

    assert session.works()


def test_a_login_that_overlaps_a_password_reset_gives_dead_tokens(store_manager, monkeypatch):
    real_authenticate = views.authenticate

    def reset_after_the_password_check(request, **credentials):
        user = real_authenticate(request, **credentials)
        views.services.reset_password(user.pk)
        return user

    monkeypatch.setattr(views, "authenticate", reset_after_the_password_check)

    assert not Session(store_manager).works()


def test_a_refresh_that_overlaps_a_password_reset_gives_dead_tokens(store_manager, monkeypatch):
    client = APIClient()
    login(client, store_manager.email)
    real_validate = views.SessionRefreshSerializer.validate

    def reset_after_the_rotation(self, attrs):
        data = real_validate(self, attrs)
        views.services.reset_password(store_manager.pk)
        return data

    monkeypatch.setattr(views.SessionRefreshSerializer, "validate", reset_after_the_rotation)

    assert refresh(client).status_code == 401
