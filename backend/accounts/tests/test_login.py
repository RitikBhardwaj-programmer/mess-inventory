"""Login, refresh cookie, rotation, logout, "who am I" and the login rate limit."""

from datetime import timedelta

import pytest
from django.db import connection
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from accounts import auth, views
from accounts.tests.helpers import (
    COOKIE,
    CSRF,
    DOMAIN,
    LOGIN,
    LOGOUT,
    ME,
    PASSWORD,
    REFRESH,
    bearer,
    login,
    make_user,
    refresh,
    use_access_token,
)

pytestmark = pytest.mark.django_db

WRONG = "wrong-password"


# --- Login ---


def test_login_returns_access_token_in_body_and_refresh_only_in_cookie(api, mess_manager):
    response = login(api, mess_manager.email)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"access", "user"}
    assert body["user"]["email"] == mess_manager.email
    assert body["user"]["role"] == "MESS_MANAGER"
    assert body["user"]["mess_name"] == "Mess A"
    access = AccessToken(body["access"])
    assert str(access["user_id"]) == str(mess_manager.pk)
    assert access.lifetime.total_seconds() == 15 * 60
    assert response.cookies[COOKIE].value
    assert response["Cache-Control"] == "no-store"


def test_refresh_cookie_flags_are_set(api, admin_user, settings):
    settings.REFRESH_COOKIE_SECURE = True  # As in production.

    cookie = login(api, admin_user.email).cookies[COOKIE]

    assert cookie["httponly"] is True
    assert cookie["secure"] is True
    assert cookie["samesite"] == "Strict"
    assert cookie["path"] == "/api/auth/"
    assert cookie["max-age"] == 7 * 24 * 60 * 60


def test_login_email_ignores_letter_case(api, admin_user):
    assert login(api, admin_user.email.upper()).status_code == 200


# PostgreSQL's UPPER() turns these letters into S, I and K, but Python's lower() does not turn
# them back. So such an address would reach the real account with a login limit of its own.
@pytest.mark.parametrize(
    "lookalike",
    ["ſtore@nitsri.ac.in", "store@nitſri.ac.in", "store@nitsrı.ac.in"],
)
def test_login_refuses_a_lookalike_of_the_email(api, store_manager, lookalike):
    response = login(api, lookalike)

    assert response.status_code == 400
    assert list(response.json()) == ["email"]
    assert COOKIE not in response.cookies


def test_a_refused_email_does_not_show_whether_the_account_exists(api, store_manager):
    answers = [
        login(api, email) for email in ("ſtore@nitsri.ac.in", "nobodyſ@nitsri.ac.in")
    ]

    assert [answer.status_code for answer in answers] == [400, 400]
    assert answers[0].json() == answers[1].json() == login(api, "not an email").json()


@pytest.mark.parametrize("password", [WRONG, PASSWORD.upper(), f"{PASSWORD} "])
def test_wrong_password_is_rejected(api, admin_user, password):
    response = login(api, admin_user.email, password)

    assert response.status_code == 401
    assert COOKIE not in response.cookies


def test_unknown_wrong_and_deactivated_get_the_same_answer(api, admin_user):
    gone = make_user("gone", is_active=False)

    unknown = login(api, f"nobody@{DOMAIN}")
    wrong = login(api, admin_user.email, WRONG)
    deactivated = login(api, gone.email)

    assert unknown.status_code == wrong.status_code == deactivated.status_code == 401
    assert unknown.json() == wrong.json() == deactivated.json()


@pytest.mark.parametrize("url", [LOGIN, REFRESH, LOGOUT])
def test_cookie_endpoints_refuse_a_request_without_the_csrf_header(api, admin_user, url):
    login(api, admin_user.email)
    body = {"email": admin_user.email, "password": PASSWORD}

    response = api.post(url, body, format="json")

    assert response.status_code == 403
    assert COOKIE not in response.cookies
    # The refused logout did not end the session.
    assert refresh(api).status_code == 200


# --- Rate limit ---


def test_sixth_attempt_gets_429_even_with_the_correct_password(api, admin_user):
    for _ in range(5):
        assert login(api, admin_user.email, WRONG).status_code == 401

    assert login(api, admin_user.email, WRONG).status_code == 429
    assert login(api, admin_user.email).status_code == 429


def test_rate_limit_counts_unknown_emails_and_ignores_letter_case(api):
    for _ in range(5):
        login(api, f"nobody@{DOMAIN}")

    assert login(api, f"NoBody@{DOMAIN}").status_code == 429


def test_rate_limit_is_per_ip_and_email(api, admin_user, store_manager):
    for _ in range(5):
        login(api, admin_user.email, WRONG, ip="10.0.0.1")

    assert login(api, admin_user.email, ip="10.0.0.1").status_code == 429
    assert login(api, admin_user.email, ip="10.0.0.2").status_code == 200
    assert login(api, store_manager.email, ip="10.0.0.1").status_code == 200


def test_successful_login_resets_the_failure_count(api, admin_user):
    for _ in range(2):
        for _ in range(4):
            assert login(api, admin_user.email, WRONG).status_code == 401
        assert login(api, admin_user.email).status_code == 200


def test_rate_limit_lasts_15_minutes_from_the_first_failure(api, admin_user):
    start = timezone.now()
    for _ in range(6):
        login(api, admin_user.email, WRONG)

    with connection.cursor() as cursor:
        cursor.execute("SELECT expires FROM django_cache")
        [(expires,)] = cursor.fetchall()
        assert timedelta(minutes=14) < expires - start <= timedelta(minutes=15, seconds=5)
        assert login(api, admin_user.email).status_code == 429
        cursor.execute("UPDATE django_cache SET expires = now() - interval '1 minute'")

    assert login(api, admin_user.email).status_code == 200


def test_attempt_is_counted_before_the_password_check(api, admin_user, monkeypatch):
    # Counting first is what stops parallel requests from all reading a count below the limit.
    seen = []
    real_authenticate = views.authenticate

    def spy(request, **credentials):
        seen.append(auth.cache.get(auth._login_key("127.0.0.1", admin_user.email)))
        return real_authenticate(request, **credentials)

    monkeypatch.setattr(views, "authenticate", spy)
    for _ in range(3):
        login(api, admin_user.email, WRONG)

    assert seen == [1, 2, 3]


# --- /me ---


def test_me_returns_the_logged_in_user(api, store_manager):
    bearer(api, store_manager)

    body = api.get(ME).json()

    assert body["email"] == store_manager.email
    assert body["role"] == "STORE_MANAGER"
    assert body["mess"] is None
    assert body["mess_name"] is None
    assert body["must_change_password"] is False


def test_me_needs_an_access_token(api, admin_user):
    assert api.get(ME).status_code == 401

    # The refresh token is not accepted in its place, nor is the cookie on its own.
    cookie = login(api, admin_user.email).cookies[COOKIE].value
    assert api.get(ME).status_code == 401
    use_access_token(api, cookie)
    assert api.get(ME).status_code == 401


def test_a_token_without_the_session_claim_is_refused(api, admin_user):
    use_access_token(api, AccessToken.for_user(admin_user))

    assert api.get(ME).status_code == 401


# --- Refresh ---


def test_refresh_returns_a_working_access_token_and_rotates_the_cookie(api, admin_user):
    old_cookie = login(api, admin_user.email).cookies[COOKIE].value

    response = refresh(api)

    assert response.status_code == 200
    assert response.json()["user"]["email"] == admin_user.email
    new_cookie = response.cookies[COOKIE]
    assert new_cookie.value and new_cookie.value != old_cookie
    assert new_cookie["httponly"] is True
    use_access_token(api, response.json()["access"])
    assert api.get(ME).status_code == 200
    # The rotated token still belongs to the session and can be refreshed again.
    assert refresh(api).status_code == 200


def test_rotated_refresh_token_cannot_be_used_again(api, admin_user):
    old_cookie = login(api, admin_user.email).cookies[COOKIE].value
    assert refresh(api).status_code == 200

    api.cookies[COOKIE] = old_cookie

    assert refresh(api).status_code == 401


def test_refresh_without_a_cookie_is_401(api):
    assert refresh(api).status_code == 401


def test_refresh_with_a_garbage_cookie_is_401_and_clears_it(api):
    api.cookies[COOKIE] = "not-a-token"

    response = refresh(api)

    assert response.status_code == 401
    assert response.cookies[COOKIE].value == ""


def test_refresh_is_401_if_the_user_no_longer_exists(api, admin_user):
    login(api, admin_user.email)
    admin_user.delete()

    assert refresh(api).status_code == 401


# --- Logout ---


def test_refresh_token_reuse_after_logout_is_refused(api, admin_user):
    cookie = login(api, admin_user.email).cookies[COOKIE].value

    response = api.post(LOGOUT, format="json", **CSRF)

    assert response.status_code == 204
    assert response.cookies[COOKIE].value == ""
    assert response.cookies[COOKIE]["max-age"] == 0
    # Even if an attacker kept a copy of the cookie, it no longer works.
    api.cookies[COOKIE] = cookie
    assert refresh(api).status_code == 401


def test_logout_ends_only_this_browsers_session(api, admin_user):
    other_browser = APIClient()
    login(other_browser, admin_user.email)
    login(api, admin_user.email)

    api.post(LOGOUT, format="json", **CSRF)

    assert refresh(other_browser).status_code == 200


def test_logout_always_succeeds(api, admin_user):
    assert api.post(LOGOUT, format="json", **CSRF).status_code == 204

    cookie = login(api, admin_user.email).cookies[COOKIE].value
    api.post(LOGOUT, format="json", **CSRF)
    api.cookies[COOKIE] = cookie
    assert api.post(LOGOUT, format="json", **CSRF).status_code == 204
