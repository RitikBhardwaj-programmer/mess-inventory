"""AC10 and role permissions across all catalog endpoints."""

import pytest

from accounts.models import User
from accounts.tests.helpers import bearer, make_mess, make_user
from catalog.tests.helpers import (
    CATEGORIES,
    ITEMS,
    MESSES,
    UNITS,
    VENDORS,
    make_category,
    make_item,
    make_unit,
    make_vendor,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def users(admin_user, store_manager, mess_manager):
    return {
        "ADMIN": admin_user,
        "STORE_MANAGER": store_manager,
        "MESS_MANAGER": mess_manager,
    }


@pytest.fixture
def catalog_targets(mess_a):
    unit = make_unit("tin", "Tin", False)
    category = make_category("Beverages")
    item_unit = make_unit("jar", "Jar", False)
    item = make_item("Tea Leaves", category=category, unit=item_unit)
    vendor = make_vendor("Kashmir Traders")
    return {
        "units": (UNITS, unit.pk, {"code": "ctn", "name": "Carton", "allows_decimal": False}),
        "categories": (CATEGORIES, category.pk, {"name": "Condiments"}),
        "items": (
            ITEMS,
            item.pk,
            {"name": "Coffee Powder", "category": category.pk, "unit": item_unit.pk},
        ),
        "messes": (MESSES, mess_a.pk, {"name": "Mess Z", "hostel_name": "Hostel Z"}),
        "vendors": (VENDORS, vendor.pk, {"name": "Valley Foods"}),
    }


ROLE_MATRIX = [
    # (resource, role, list_get, post, detail_get, patch, put, delete)
    ("units", "ADMIN", 200, 403, 200, 403, 403, 403),
    ("units", "STORE_MANAGER", 200, 201, 200, 200, 405, 204),
    ("units", "MESS_MANAGER", 200, 403, 200, 403, 403, 403),
    ("categories", "ADMIN", 200, 201, 200, 200, 405, 405),
    ("categories", "STORE_MANAGER", 200, 403, 200, 403, 403, 403),
    ("categories", "MESS_MANAGER", 200, 403, 200, 403, 403, 403),
    ("items", "ADMIN", 200, 201, 200, 200, 405, 405),
    ("items", "STORE_MANAGER", 200, 201, 200, 200, 405, 405),
    ("items", "MESS_MANAGER", 200, 403, 200, 403, 403, 403),
    ("messes", "ADMIN", 200, 201, 200, 200, 405, 405),
    ("messes", "STORE_MANAGER", 200, 403, 200, 403, 403, 403),
    ("messes", "MESS_MANAGER", 200, 403, 200, 403, 403, 403),
    ("vendors", "ADMIN", 200, 201, 200, 200, 405, 405),
    ("vendors", "STORE_MANAGER", 200, 403, 200, 403, 403, 403),
    ("vendors", "MESS_MANAGER", 403, 403, 403, 403, 403, 403),
]


@pytest.mark.parametrize(
    ("resource", "role", "list_get", "post", "detail_get", "patch", "put", "delete"),
    ROLE_MATRIX,
)
def test_ac10_role_matrix(
    api, users, catalog_targets, resource, role, list_get, post, detail_get, patch, put, delete
):
    base_url, target_pk, payload = catalog_targets[resource]
    detail_url = f"{base_url}{target_pk}/"
    patch_payload = {next(iter(payload)): "Updated Name"}
    if resource == "units":
        patch_payload = {"name": "Updated Unit"}

    bearer(api, users[role])

    assert api.get(base_url).status_code == list_get
    assert api.post(base_url, payload, format="json").status_code == post
    assert api.get(detail_url).status_code == detail_get
    assert api.patch(detail_url, patch_payload, format="json").status_code == patch
    assert api.put(detail_url, payload, format="json").status_code == put
    assert api.delete(detail_url).status_code == delete


@pytest.mark.parametrize("resource", ["units", "categories", "items", "messes", "vendors"])
def test_ac10_anonymous_requests_are_401(api, catalog_targets, resource):
    base_url, target_pk, payload = catalog_targets[resource]
    detail_url = f"{base_url}{target_pk}/"

    assert api.get(base_url).status_code == 401
    assert api.post(base_url, payload, format="json").status_code == 401
    assert api.get(detail_url).status_code == 401
    assert api.patch(detail_url, payload, format="json").status_code == 401
    assert api.put(detail_url, payload, format="json").status_code == 401
    assert api.delete(detail_url).status_code == 401


def test_ac10_temporary_password_user_cannot_reach_catalog(api):
    mess = make_mess("Mess Temp")
    temp_user = make_user(
        "temp.manager", role=User.Role.MESS_MANAGER, mess=mess, must_change_password=True
    )
    bearer(api, temp_user)

    assert api.get(UNITS).status_code == 403
