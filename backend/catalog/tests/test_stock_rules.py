"""Rules of units and items that depend on the stock ledger (spec section 5).

The same rules against a movement at the same moment: stock/tests/test_concurrency.py.
"""

from datetime import date
from uuid import uuid4

import pytest

from accounts.tests.helpers import bearer
from catalog.models import CatalogEvent, Item, Unit
from catalog.tests.helpers import ITEMS, UNITS, make_item, make_unit, make_vendor
from stock.models import StockMovement, StockRequest

pytestmark = pytest.mark.django_db


@pytest.fixture
def unit(db):
    return make_unit("tin", "Tin", True)


@pytest.fixture
def item(unit):
    return make_item("Ghee", unit=unit)


@pytest.fixture
def move(store_manager):
    def create(item, quantity):
        request = StockRequest.objects.create(
            request_id=uuid4(), action="TEST", payload={}, created_by=store_manager
        )
        return StockMovement.objects.create(
            request=request,
            created_by=store_manager,
            type="RECEIPT",
            vendor=make_vendor(f"Vendor {uuid4()}"),
            item=item,
            quantity=quantity,
            date=date(2026, 12, 1),
        )

    return create


@pytest.fixture
def store(api, admin_user):
    """The Admin: the only role that edits units and items."""
    bearer(api, admin_user)
    return api


def test_an_items_unit_cannot_change_after_its_first_movement(store, item, move):
    other = make_unit("jar", "Jar", True)
    url = f"{ITEMS}{item.pk}/"
    assert store.patch(url, {"unit": other.pk}, format="json").status_code == 200
    move(item, 1)

    response = store.patch(url, {"unit": item.unit_id, "name": "Pure Ghee"}, format="json")

    assert response.status_code == 400
    assert "already has stock movements" in response.json()["unit"][0]
    saved = Item.objects.get(pk=item.pk)
    assert (saved.unit, saved.name) == (other, "Ghee")
    assert CatalogEvent.objects.filter(model_name="Item").count() == 1


def test_an_item_with_movements_can_change_everything_else(store, item, move):
    move(item, 1)

    # A form sends the unit too, unchanged.
    body = {"unit": item.unit_id, "name": "Pure Ghee", "is_active": False}
    response = store.patch(f"{ITEMS}{item.pk}/", body, format="json")

    assert response.status_code == 200
    assert response.json()["name"] == "Pure Ghee"


def test_movements_of_another_item_do_not_matter(store, item, unit, move):
    move(make_item("Oil", unit=unit), 1)
    other = make_unit("jar", "Jar", True)

    assert store.patch(f"{ITEMS}{item.pk}/", {"unit": other.pk}, format="json").status_code == 200


def test_a_unit_with_decimal_movements_stays_decimal(store, unit, item, move):
    # The whole numbers before and after must not hide the decimal one.
    for quantity in ("2", "2.5", "3"):
        move(item, quantity)

    response = store.patch(f"{UNITS}{unit.pk}/", {"allows_decimal": False}, format="json")

    assert response.status_code == 400
    assert "decimal quantities" in response.json()["allows_decimal"][0]
    assert Unit.objects.get(pk=unit.pk).allows_decimal is True


def test_a_unit_with_whole_movements_can_become_whole_numbers_only(store, unit, item, move):
    move(item, "2.000")
    move(make_item("Milk", unit=make_unit("jug", "Jug", True)), "2.5")  # Another unit.

    response = store.patch(f"{UNITS}{unit.pk}/", {"allows_decimal": False}, format="json")

    assert response.status_code == 200
    assert Unit.objects.get(pk=unit.pk).allows_decimal is False


def test_a_unit_with_decimal_movements_can_change_its_name(store, unit, item, move):
    move(item, "2.5")

    body = {"name": "Big tin", "allows_decimal": True}

    assert store.patch(f"{UNITS}{unit.pk}/", body, format="json").status_code == 200
