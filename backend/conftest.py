"""Fixtures shared by every app's tests."""

import pytest
from rest_framework.test import APIClient

from accounts.models import User
from accounts.tests.helpers import DOMAIN, make_mess, make_user


@pytest.fixture(autouse=True)
def _auth_settings(settings):
    # Tests do not depend on the developer's .env values.
    settings.ALLOWED_EMAIL_DOMAIN = DOMAIN
    settings.NUM_PROXIES = 0
    # Faster hashing; the hasher is not what these tests check.
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def mess_a(db):
    return make_mess("Mess A")


@pytest.fixture
def mess_b(db):
    return make_mess("Mess B")


@pytest.fixture
def admin_user(db):
    return make_user("admin", role=User.Role.ADMIN)


@pytest.fixture
def store_manager(db):
    return make_user("store", role=User.Role.STORE_MANAGER)


@pytest.fixture
def mess_manager(mess_a):
    return make_user("mess.a", role=User.Role.MESS_MANAGER, mess=mess_a)
