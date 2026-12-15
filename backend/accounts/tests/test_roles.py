"""AC10 and AC6: the parts that stage 2 can test.

AC10 (each role reaches only its own screens and endpoints): here, the Admin endpoints and the
three permission classes. Still open: the catalog, stock and report endpoints (stages 3-5) and
the real screens (stage 6).

AC6 (a Mess Manager cannot read or change another mess's data, 404): here, the queryset helper,
also behind a view. Still open: the same check on every real stock endpoint (stage 4) and on
the reports (stage 5).
"""

import pytest
from django.contrib.auth.models import AnonymousUser
from rest_framework import generics, serializers
from rest_framework.test import APIRequestFactory, force_authenticate

from accounts.models import User
from accounts.permissions import (
    IsAdminRole,
    IsMessManager,
    IsStoreManager,
    limit_to_own_mess,
)
from accounts.tests.helpers import DOMAIN, USERS, bearer, make_user
from catalog.models import Mess

pytestmark = pytest.mark.django_db

PERMISSIONS = {
    "ADMIN": IsAdminRole,
    "STORE_MANAGER": IsStoreManager,
    "MESS_MANAGER": IsMessManager,
}


@pytest.fixture
def users(admin_user, store_manager, mess_manager):
    return {"ADMIN": admin_user, "STORE_MANAGER": store_manager, "MESS_MANAGER": mess_manager}


def allows(permission, user):
    request = APIRequestFactory().get("/")
    request.user = user
    return permission().has_permission(request, None)


# --- AC10 ---


def admin_requests(target_id):
    """Every Admin endpoint, as (method, url, body)."""
    detail = f"{USERS}{target_id}/"
    return [
        ("get", USERS, None),
        ("post", USERS, {"email": f"new@{DOMAIN}", "first_name": "New", "role": "ADMIN"}),
        ("get", detail, None),
        ("patch", detail, {"first_name": "Changed"}),
        ("post", f"{detail}deactivate/", None),
        ("post", f"{detail}activate/", None),
        ("post", f"{detail}reset-password/", None),
    ]


@pytest.mark.parametrize("role", ["STORE_MANAGER", "MESS_MANAGER"])
def test_ac10_other_roles_get_403_on_every_admin_endpoint(api, users, role):
    target = users["ADMIN"]
    before = User.objects.filter(pk=target.pk).values().get()
    bearer(api, users[role])

    # 403 also for a user that does not exist, so the answer does not show which ids do.
    for target_id in (target.pk, 999999):
        for method, url, body in admin_requests(target_id):
            response = getattr(api, method)(url, body, format="json")
            assert response.status_code == 403, (method, url)

    assert User.objects.filter(pk=target.pk).values().get() == before
    assert User.objects.count() == 3


def test_ac10_without_a_login_every_admin_endpoint_is_401(api, admin_user):
    for method, url, body in admin_requests(admin_user.pk):
        response = getattr(api, method)(url, body, format="json")
        assert response.status_code == 401, (method, url)


def test_ac10_an_admin_reaches_the_admin_endpoints(api, users):
    bearer(api, users["ADMIN"])

    assert api.get(USERS).status_code == 200


@pytest.mark.parametrize("role", PERMISSIONS)
def test_ac10_each_permission_class_allows_exactly_one_role(users, role):
    for name, permission in PERMISSIONS.items():
        assert allows(permission, users[role]) is (name == role)


def test_ac10_permission_classes_ignore_django_staff_and_superuser_flags(store_manager):
    store_manager.is_staff = store_manager.is_superuser = True

    assert not allows(IsAdminRole, store_manager)
    assert not allows(IsMessManager, store_manager)


@pytest.mark.parametrize("permission", PERMISSIONS.values())
def test_ac10_permission_classes_refuse_anonymous_and_inactive_users(users, permission):
    assert not allows(permission, AnonymousUser())
    for user in users.values():
        user.is_active = False
        assert not allows(permission, user)


# --- AC6 ---


@pytest.fixture
def other_manager(mess_b):
    return make_user("mess.b", role=User.Role.MESS_MANAGER, mess=mess_b)


class MessSerializer(serializers.ModelSerializer):
    class Meta:
        model = Mess
        fields = ["id", "name"]


class MessDetail(generics.RetrieveUpdateAPIView):
    """A stand-in for the real endpoints of stages 3 and 4, used the way they will use it."""

    permission_classes = [IsMessManager | IsAdminRole]
    serializer_class = MessSerializer

    def get_queryset(self):
        return limit_to_own_mess(Mess.objects.all(), self.request.user, mess_field="pk")


def call_mess_detail(user, method, mess):
    request = getattr(APIRequestFactory(), method)("/", {"name": "Changed"})
    force_authenticate(request, user)
    return MessDetail.as_view()(request, pk=mess.pk).status_code


def test_ac6_another_mess_is_404_for_reading_and_changing(mess_manager, mess_a, mess_b):
    assert call_mess_detail(mess_manager, "get", mess_a) == 200
    for method in ("get", "put", "patch"):
        assert call_mess_detail(mess_manager, method, mess_b) == 404

    mess_b.refresh_from_db()
    assert mess_b.name == "Mess B"


def test_ac6_a_role_without_access_gets_403_not_404(store_manager, admin_user, mess_a):
    assert call_mess_detail(store_manager, "get", mess_a) == 403
    assert call_mess_detail(admin_user, "get", mess_a) == 200


def test_ac6_the_helper_limits_only_the_mess_manager(
    admin_user, store_manager, mess_manager, other_manager
):
    # `User` is the only model with a nullable link to a mess so far. Like a ledger row of the
    # store, the Admin and the Store Manager have no mess.
    def seen_by(user):
        return set(limit_to_own_mess(User.objects.all(), user))

    everyone = {admin_user, store_manager, mess_manager, other_manager}
    assert seen_by(admin_user) == seen_by(store_manager) == everyone
    assert seen_by(mess_manager) == {mess_manager}
    assert seen_by(other_manager) == {other_manager}


def test_ac6_the_helper_returns_nothing_if_the_mess_or_role_is_unknown(users):
    broken = User(role=User.Role.MESS_MANAGER, mess=None)
    no_role = User(role="")

    for user in (broken, no_role, AnonymousUser()):
        assert not limit_to_own_mess(User.objects.all(), user).exists()


def test_ac6_the_helper_follows_a_path_to_the_mess(mess_manager, other_manager, mess_a):
    messes = limit_to_own_mess(Mess.objects.all(), mess_manager, mess_field="managers__mess")

    assert list(messes) == [mess_a]
