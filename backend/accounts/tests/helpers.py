from rest_framework.test import APIClient

from accounts.models import User
from catalog.models import Mess

DOMAIN = "nitsri.ac.in"
PASSWORD = "Tr1cky-Horse-Battery"
NEW_PASSWORD = "An0ther-Lamp-Window"
# The CSRF guard header that login, refresh and logout require.
CSRF = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}
COOKIE = "refresh_token"

LOGIN = "/api/auth/login/"
REFRESH = "/api/auth/refresh/"
LOGOUT = "/api/auth/logout/"
ME = "/api/auth/me/"
CHANGE_PASSWORD = "/api/auth/change-password/"
USERS = "/api/users/"


def make_mess(name="Mess A"):
    return Mess.objects.create(name=name, hostel_name=f"{name} Hostel")


def make_user(email, role=User.Role.ADMIN, **fields):
    fields.setdefault("password", PASSWORD)
    fields.setdefault("first_name", "Test")
    return User.objects.create_user(f"{email}@{DOMAIN}", role=role, **fields)


def login(api, email, password=PASSWORD, ip="127.0.0.1"):
    return api.post(
        LOGIN, {"email": email, "password": password}, format="json", REMOTE_ADDR=ip, **CSRF
    )


def use_access_token(api, token):
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")


def bearer(api, user, password=PASSWORD):
    """Log `user` in and send its access token on every later request."""
    response = login(api, user.email, password)
    assert response.status_code == 200, response.json()
    use_access_token(api, response.json()["access"])
    return response


def client_for(user):
    client = APIClient()
    bearer(client, user)
    return client


def refresh(api):
    return api.post(REFRESH, format="json", **CSRF)


def codes(results):
    """The status codes of parallel requests; shows an exception instead of hiding it."""
    assert all(hasattr(result, "status_code") for result in results), results
    return [result.status_code for result in results]


def change_password(api, current=PASSWORD, new=NEW_PASSWORD):
    return api.post(
        CHANGE_PASSWORD, {"current_password": current, "new_password": new}, format="json"
    )
