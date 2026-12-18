"""AC2: a receipt with several items raises the store stock by those amounts."""

import pytest

from stock.models import StockMovement, StockRequest
from stock.tests.helpers import RECEIPTS, WASTAGE, days_ago, entry, post

pytestmark = pytest.mark.django_db


def test_ac2_receipt_with_several_items_raises_the_store_stock(
    receive, store_manager, vendor, rice, eggs, store_stock
):
    rows = receive({rice: "100.5", eggs: 30}, invoice_no="INV-7", note="morning truck")

    assert store_stock() == {"Rice": 100.5, "Eggs": 30}
    assert [(row["type"], row["item"], row["quantity"]) for row in rows] == [
        ("RECEIPT", rice.pk, "100.500"),
        ("RECEIPT", eggs.pk, "30.000"),
    ]
    for row in rows:
        assert row["vendor"] == vendor.pk
        assert row["invoice_no"] == "INV-7"
        assert row["note"] == "morning truck"
        assert row["date"] == days_ago(0)
        assert row["mess"] is None
        assert row["status"] == ""
        assert row["created_by"] == store_manager.pk
        assert row["created_at"]


def test_ac2_receipts_add_up(receive, rice, store_stock):
    receive({rice: "0.001"})
    receive({rice: 10})

    assert str(store_stock()["Rice"]) == "10.001"


def test_ac2_one_wrong_row_saves_nothing_and_marks_that_row(
    store, vendor, rice, eggs, dal, store_stock
):
    body = entry({rice: 10, eggs: "2.5", dal: 5}, vendor=vendor.pk)

    errors = post(store, RECEIPTS, body, expect=400).json()["rows"]

    assert list(errors) == ["1"]
    assert "whole number" in errors["1"]["quantity"][0]
    assert store_stock() == {}
    assert not StockRequest.objects.exists()


def test_ac2_the_same_request_id_works_after_a_refused_save(store, vendor, eggs, store_stock):
    body = entry({eggs: "2.5"}, vendor=vendor.pk)
    post(store, RECEIPTS, body, expect=400)
    body["rows"][0]["quantity"] = "2"

    post(store, RECEIPTS, body, expect=201)

    assert store_stock() == {"Eggs": 2}


@pytest.mark.parametrize("quantity", ["0", "-1", "0.0001", "1.2345", "NaN", "Infinity", "", None])
def test_ac2_invalid_quantity_is_refused(store, vendor, rice, quantity):
    body = entry([{"item": rice.pk, "quantity": quantity}], vendor=vendor.pk)

    errors = post(store, RECEIPTS, body, expect=400).json()

    assert "quantity" in errors["rows"]["0"]
    assert not StockMovement.objects.exists()


def test_ac2_an_item_twice_in_one_receipt_is_refused(store, vendor, rice):
    rows = [{"item": rice.pk, "quantity": "1"}, {"item": rice.pk, "quantity": "2"}]

    errors = post(store, RECEIPTS, entry(rows, vendor=vendor.pk), expect=400).json()["rows"]

    assert errors == {"1": {"item": ["This item is in the list twice."]}}


def test_ac2_receipt_needs_an_active_item_and_vendor(store, vendor, rice, dal):
    dal.is_active = False
    dal.save()
    errors = post(store, RECEIPTS, entry({rice: 1, dal: 1}, vendor=vendor.pk), expect=400).json()
    assert errors == {"rows": {"1": {"item": ["This item is inactive."]}}}

    vendor.is_active = False
    vendor.save()
    errors = post(store, RECEIPTS, entry({rice: 1}, vendor=vendor.pk), expect=400).json()
    assert errors == {"vendor": ["This vendor is inactive."]}
    assert not StockMovement.objects.exists()


@pytest.mark.parametrize("missing", ["request_id", "vendor", "date", "rows"])
def test_ac2_required_fields(store, vendor, rice, missing):
    body = entry({rice: 1}, vendor=vendor.pk)
    del body[missing]

    assert list(post(store, RECEIPTS, body, expect=400).json()) == [missing]


def test_ac2_receipt_without_rows_is_refused(store, vendor):
    assert "rows" in post(store, RECEIPTS, entry([], vendor=vendor.pk), expect=400).json()


def test_ac1_only_the_admin_adds_an_item_and_the_store_can_receive_it(
    admin, store, receive, rice, store_stock
):
    body = {"name": "Saffron", "category": rice.category_id, "unit": rice.unit_id}
    post(store, "/api/items/", body, expect=403)
    item_id = post(admin, "/api/items/", body, expect=201).json()["id"]

    receive([{"item": item_id, "quantity": "2"}])

    assert store_stock() == {"Saffron": 2}


# --- Repeated saves (spec section 8, double-clicked Save) ---


def test_a_repeated_request_id_returns_the_first_result(store, vendor, rice, store_stock):
    body = entry({rice: 10}, vendor=vendor.pk)

    first = post(store, RECEIPTS, body, expect=201)
    second = post(store, RECEIPTS, body, expect=200)

    assert second.json() == first.json()
    assert store_stock() == {"Rice": 10}


def test_a_request_id_is_refused_for_other_content(store, vendor, rice, store_stock):
    body = entry({rice: 10}, vendor=vendor.pk)
    post(store, RECEIPTS, body, expect=201)

    changed = {**body, "rows": [{"item": rice.pk, "quantity": "11"}]}

    assert "request_id" in post(store, RECEIPTS, changed, expect=400).json()
    assert store_stock() == {"Rice": 10}


def test_a_request_id_of_another_user_is_refused_and_shows_nothing(
    mess, store, receive, rice, store_stock
):
    # Wastage is the one entry that both managers may make, each at their own location.
    receive({rice: 10})
    body = entry([{"item": rice.pk, "quantity": "1", "reason": "rats"}])
    post(store, WASTAGE, body, expect=201)

    assert list(post(mess, WASTAGE, body, expect=400).json()) == ["request_id"]
    assert store_stock() == {"Rice": 9}
