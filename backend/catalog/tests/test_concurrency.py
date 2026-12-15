"""Concurrent catalog writes, each on its own database connection."""

from threading import Barrier, Thread

import pytest
from django.db import connection
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from accounts.models import User
from accounts.tests.helpers import bearer, make_user
from catalog import services
from catalog.models import CatalogEvent, Category, Item, Unit, UnitKey, Vendor
from catalog.tests.helpers import ITEMS, UNITS

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture(autouse=True)
def _clean_catalog():
    CatalogEvent.objects.all().delete()
    Item.objects.all().delete()
    Unit.objects.all().delete()
    Category.objects.all().delete()
    Vendor.objects.all().delete()
    yield
    CatalogEvent.objects.all().delete()
    Item.objects.all().delete()
    Unit.objects.all().delete()
    Category.objects.all().delete()
    Vendor.objects.all().delete()


def at_once(*calls):
    """Run the calls in parallel and return their results in order."""
    barrier = Barrier(len(calls))
    results = [None] * len(calls)

    def run(index, call):
        try:
            barrier.wait(timeout=10)
            results[index] = call()
        except Exception as exc:  # noqa: BLE001 - shown by the assertion in the test.
            results[index] = exc
        finally:
            connection.close()

    threads = [Thread(target=run, args=item) for item in enumerate(calls)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    return results


def _store_clients():
    # Bypassing the single-active-store-manager constraint isn't needed: two requests with the
    # same authenticated Store Manager user simulate double-click / concurrent tabs.
    store = make_user("store", role=User.Role.STORE_MANAGER)
    clients = []
    for _ in range(2):
        client = APIClient()
        bearer(client, store)
        clients.append(client)
    return clients


def test_two_requests_cannot_both_create_the_same_unit():
    c1, c2 = _store_clients()

    responses = at_once(
        lambda: c1.post(
            UNITS, {"code": "kg", "name": "Kilogram", "allows_decimal": True}, format="json"
        ),
        lambda: c2.post(
            UNITS, {"code": "K.G.", "name": "Kilos", "allows_decimal": True}, format="json"
        ),
    )

    assert sorted(r.status_code for r in responses) == [201, 400]
    [winner] = [r for r in responses if r.status_code == 201]
    [refused] = [r for r in responses if r.status_code == 400]
    expected_msg = f"Same as existing unit: {winner.json()['code']}"
    assert refused.json()["code"] == [expected_msg]
    assert Unit.objects.count() == 1
    assert UnitKey.objects.count() == 1
    assert CatalogEvent.objects.filter(model_name="Unit").count() == 1


def test_two_requests_cannot_create_units_when_code_matches_other_name():
    c1, c2 = _store_clients()

    responses = at_once(
        lambda: c1.post(
            UNITS, {"code": "bx", "name": "Carton", "allows_decimal": False}, format="json"
        ),
        lambda: c2.post(
            UNITS, {"code": "carton", "name": "Crate", "allows_decimal": False}, format="json"
        ),
    )

    assert sorted(r.status_code for r in responses) == [201, 400]
    [winner] = [r for r in responses if r.status_code == 201]
    [refused] = [r for r in responses if r.status_code == 400]
    assert f"Same as existing unit: {winner.json()['code']}" in str(refused.json())
    assert Unit.objects.count() == 1
    assert CatalogEvent.objects.filter(model_name="Unit").count() == 1


def test_the_second_of_two_open_unit_transactions_waits_and_then_fails(monkeypatch):
    store = make_user("store", role=User.Role.STORE_MANAGER)
    both_open = Barrier(2)
    real_create = UnitKey.objects.create

    def create_together(*args, **kwargs):
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM catalog_unitkey WHERE key = 'kg'")
            assert cursor.fetchone() == (0,)
        both_open.wait(timeout=10)
        return real_create(*args, **kwargs)

    monkeypatch.setattr(UnitKey.objects, "create", create_together)

    def create(code, name):
        services.create_unit({"code": code, "name": name, "allows_decimal": True}, actor=store)
        return "created"

    results = at_once(
        lambda: create("kg", "Kilogram"),
        lambda: create("Kgs", "Kilo"),
    )

    assert results.count("created") == 1
    [error] = [result for result in results if result != "created"]
    assert isinstance(error, ValidationError), repr(error)
    assert "Same as existing unit:" in str(error.detail)
    assert Unit.objects.count() == 1
    assert UnitKey.objects.count() == 1
    assert CatalogEvent.objects.filter(model_name="Unit").count() == 1


def test_two_requests_cannot_create_duplicate_item_ignoring_case():
    admin = make_user("admin", role=User.Role.ADMIN)
    store = make_user("store", role=User.Role.STORE_MANAGER)
    c1, c2 = APIClient(), APIClient()
    bearer(c1, admin)
    bearer(c2, store)

    category = Category.objects.create(name="Grains")
    unit = Unit.objects.create(code="kg", name="Kilogram", allows_decimal=True)
    UnitKey.objects.create(key="kg", unit=unit)

    responses = at_once(
        lambda: c1.post(
            ITEMS,
            {"name": "Basmati Rice", "category": category.pk, "unit": unit.pk},
            format="json",
        ),
        lambda: c2.post(
            ITEMS,
            {"name": "basmati rice", "category": category.pk, "unit": unit.pk},
            format="json",
        ),
    )

    assert sorted(r.status_code for r in responses) == [201, 400]
    [refused] = [r for r in responses if r.status_code == 400]
    assert "name" in refused.json()
    assert Item.objects.count() == 1
    assert CatalogEvent.objects.filter(model_name="Item").count() == 1
