"""The movement list and the balance lists."""

import pytest

from stock.tests.helpers import (
    CONSUMPTION,
    MOVEMENTS,
    STORE_BALANCE,
    days_ago,
    in_stock,
    mess_balance_url,
    save,
)

pytestmark = pytest.mark.django_db


def ids(client, **params):
    response = client.get(MOVEMENTS, params)
    assert response.status_code == 200, response.content
    return [row["id"] for row in response.json()["results"]]


def test_movements_are_filtered_and_newest_first(
    receive, send, admin, vendor, mess_a, mess_b, rice, dal
):
    [old] = receive({rice: 10}, date=days_ago(2))
    [new_rice, new_dal] = receive({rice: 10, dal: 10})
    [to_a] = send(mess_a, {rice: 1}, date=days_ago(1))
    [to_b] = send(mess_b, {dal: 1}, date=days_ago(1))
    old, new_rice, new_dal, to_a, to_b = (row["id"] for row in (old, new_rice, new_dal, to_a, to_b))

    assert ids(admin) == [new_dal, new_rice, to_b, to_a, old]
    assert ids(admin, type="ISSUE") == [to_b, to_a]
    assert ids(admin, type=["ISSUE", "RECEIPT"], item=dal.pk) == [new_dal, to_b]
    assert ids(admin, status="PENDING", mess=mess_a.pk) == [to_a]
    assert ids(admin, status=["PENDING", "DISPUTED"]) == [to_b, to_a]
    assert ids(admin, vendor=vendor.pk, date_to=days_ago(1)) == [old]
    assert ids(admin, date_from=days_ago(1), date_to=days_ago(1)) == [to_b, to_a]
    assert ids(admin, category=rice.category_id, date_to=days_ago(2)) == [old]
    assert ids(admin, item=10**30) == []


@pytest.mark.parametrize(
    "params", [{"date_from": "soon"}, {"type": "GIFT"}, {"status": "LOST"}, {"mess": "x"}]
)
def test_a_wrong_filter_is_an_error_and_not_an_unfiltered_list(admin, params):
    response = admin.get(MOVEMENTS, params)

    assert response.status_code == 400
    assert list(response.json()) == list(params)


def test_the_movement_list_has_pages_and_a_fixed_number_of_queries(
    receive, admin, rice, dal, eggs, django_assert_max_num_queries
):
    for _ in range(17):
        receive({rice: 1, dal: 1, eggs: 1})

    with django_assert_max_num_queries(8):
        body = admin.get(MOVEMENTS).json()

    assert body["count"] == 51
    assert len(body["results"]) == 50


def test_balances_show_every_active_item_and_inactive_ones_with_stock(
    receive, store, rice, dal, eggs
):
    receive({rice: "1.5"})
    for item in (rice, eggs):
        item.is_active = False
        item.save()

    rows = {row["item_name"]: row for row in store.get(STORE_BALANCE).json()}

    assert list(rows) == ["Dal", "Rice"]
    assert rows["Dal"]["balance"] == "0.000"
    assert rows["Rice"]["balance"] == "1.500"
    assert rows["Rice"]["unit_code"] == "kg"
    assert in_stock(store, STORE_BALANCE) == {"Rice": 1.5}


def test_the_mess_sees_its_own_balance(stock_mess, mess, mess_a, rice, dal):
    """The daily consumption form lists every item that the mess has in stock (spec flow 4)."""
    stock_mess({rice: 10, dal: 3})
    save(mess, CONSUMPTION, {dal: 3})

    assert in_stock(mess, mess_balance_url(mess_a)) == {"Rice": 10}


def test_balances_can_be_filtered_by_category(receive, store, rice):
    from catalog.tests.helpers import ensure_category, make_item

    milk = make_item("Milk", category=ensure_category("Dairy"))
    receive({rice: 1, milk: 2})

    response = store.get(STORE_BALANCE, {"category": milk.category_id})

    assert [row["item_name"] for row in response.json()] == ["Milk"]


def test_a_large_total_is_shown_in_full(receive, store, rice):
    for _ in range(2):
        receive({rice: "999999999.999"})

    [row] = store.get(STORE_BALANCE).json()

    assert row["balance"] == "1999999999.998"
