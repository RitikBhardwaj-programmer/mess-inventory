"""Two stock writes at the same moment, each on its own database connection.

The fixture `overlap` is in backend/conftest.py.
"""

import pytest

from accounts.models import User
from accounts.tests.helpers import USERS, client_for, codes, make_user
from accounts.tests.test_concurrency import at_once
from catalog import services as catalog_services
from catalog.models import Item, Unit
from stock import services
from stock.models import StockMovement, StockRequest
from stock.tests.helpers import (
    CONSUMPTION,
    ISSUES,
    MOVEMENTS,
    RECEIPTS,
    STOCK,
    correction,
    entry,
    post,
)

# Real commits: the threads must see each other's rows.
pytestmark = pytest.mark.django_db(transaction=True)


def test_ac3_two_issues_of_the_last_stock(
    overlap, receive, store, store_manager, mess_a, mess_b, rice, store_stock
):
    receive({rice: 10})
    second_tab = client_for(store_manager)

    results = overlap(
        services,
        "_lock_items",
        lambda: post(store, ISSUES, entry({rice: 10}, mess=mess_a.pk)),
        lambda: post(second_tab, ISSUES, entry({rice: 10}, mess=mess_b.pk)),
    )

    assert codes(results) == [201, 400]
    assert results[1].json() == {"rows": {"0": {"quantity": ["Only 0 kg in stock."]}}}
    assert store_stock() == {}


def test_ac3_many_issues_at_once_never_take_more_than_the_stock(
    receive, store_manager, mess_a, rice, store_stock
):
    receive({rice: 10})
    clients = [client_for(store_manager) for _ in range(6)]

    results = at_once(
        *[
            lambda client=client: post(client, ISSUES, entry({rice: 3}, mess=mess_a.pk))
            for client in clients
        ]
    )

    assert sorted(codes(results)) == [201, 201, 201, 400, 400, 400]
    assert store_stock() == {"Rice": 1}


def test_ac4_loss_resolution_against_an_issue(
    overlap, disputed, admin, store, mess_b, rice, store_stock, mess_stock
):
    """100 received, 60 disputed, 40 in the store. During the resolution the 60 are briefly back
    in the store, but the other issue must not see them."""
    body = {**correction(), "received_quantity": "50", "note": "lost"}

    results = overlap(
        services,
        "_set_status",
        lambda: post(admin, f"{disputed}resolve-loss/", body),
        lambda: post(store, ISSUES, entry({rice: 41}, mess=mess_b.pk)),
    )

    assert codes(results) == [201, 400]
    assert results[1].json() == {"rows": {"0": {"quantity": ["Only 40 kg in stock."]}}}
    assert (store_stock(), mess_stock()) == ({"Rice": 40}, {"Rice": 50})


def test_ac4_an_issue_of_the_last_stock_against_loss_resolution(
    overlap, disputed, admin, store, mess_b, rice, store_stock, mess_stock
):
    body = {**correction(), "received_quantity": "50", "note": "lost"}

    results = overlap(
        services,
        "_lock_items",
        lambda: post(store, ISSUES, entry({rice: 40}, mess=mess_b.pk)),
        lambda: post(admin, f"{disputed}resolve-loss/", body),
    )

    assert codes(results) == [201, 201]
    assert (store_stock(), mess_stock()) == ({}, {"Rice": 50})


def test_ac4_two_different_resolutions_of_one_dispute(
    overlap, disputed, admin, admin_user, store_stock, mess_stock
):
    second_tab = client_for(admin_user)
    body = {**correction(), "received_quantity": "50", "note": "lost"}

    results = overlap(
        services,
        "_lock_items",
        lambda: post(admin, f"{disputed}resolve-confirm/", {"note": "ok"}),
        lambda: post(second_tab, f"{disputed}resolve-loss/", body),
    )

    assert codes(results) == [200, 400]
    assert (store_stock(), mess_stock()) == ({"Rice": 40}, {"Rice": 60})


def test_ac4_two_accepts_of_one_issue(
    overlap, receive, send, mess, mess_manager, mess_a, rice, mess_stock
):
    receive({rice: 10})
    [row] = send(mess_a, {rice: 10})
    second_tab = client_for(mess_manager)
    url = f"{STOCK}issues/{row['id']}/accept/"

    results = overlap(
        services, "_lock_items", lambda: post(mess, url), lambda: post(second_tab, url)
    )

    assert codes(results) == [200, 400]
    assert mess_stock() == {"Rice": 10}


def test_ac4_accept_against_cancel(
    overlap, receive, send, store, mess, mess_a, rice, store_stock, mess_stock
):
    receive({rice: 10})
    [row] = send(mess_a, {rice: 10})
    url = f"{STOCK}issues/{row['id']}/"

    results = overlap(
        services,
        "_lock_items",
        lambda: post(store, f"{url}cancel/"),
        lambda: post(mess, f"{url}accept/"),
    )

    assert codes(results) == [200, 400]
    assert (store_stock(), mess_stock()) == ({"Rice": 10}, {})


def test_ac8_two_reversals_of_one_row(overlap, receive, store, store_manager, rice, store_stock):
    receive({rice: 50})
    [row] = receive({rice: 10})
    second_tab = client_for(store_manager)
    url = f"{MOVEMENTS}{row['id']}/correct/"

    results = overlap(
        services,
        "_lock_items",
        lambda: post(store, url, correction()),
        lambda: post(second_tab, url, correction()),
    )

    assert codes(results) == [201, 400]
    assert "already corrected" in results[1].json()["detail"]
    assert store_stock() == {"Rice": 50}


def test_ac8_reversal_of_a_receipt_against_an_issue(
    overlap, receive, store, store_manager, mess_a, rice, store_stock
):
    [row] = receive({rice: 10})
    second_tab = client_for(store_manager)

    results = overlap(
        services,
        "_lock_items",
        lambda: post(store, ISSUES, entry({rice: 10}, mess=mess_a.pk)),
        lambda: post(second_tab, f"{MOVEMENTS}{row['id']}/correct/", correction()),
    )

    assert codes(results) == [201, 400]
    assert store_stock() == {}


def test_ac8_a_correction_waits_for_a_consumption_and_is_refused(
    overlap, stock_mess, admin, mess, rice, store_stock, mess_stock
):
    """40 accepted. While 35 are being eaten, the Admin corrects the 40 to 30."""
    [row] = stock_mess({rice: 40})
    body = correction(replacement={"quantity": "30"})

    results = overlap(
        services,
        "_lock_items",
        lambda: post(mess, CONSUMPTION, entry({rice: 35})),
        lambda: post(admin, f"{MOVEMENTS}{row['id']}/correct/", body),
    )

    assert codes(results) == [201, 400]
    assert results[1].json() == {"detail": "This would leave Rice in Mess A at -5 kg."}
    assert (store_stock(), mess_stock()) == ({}, {"Rice": 5})


@pytest.mark.parametrize(("eaten", "status", "left"), [(35, 400, 30), (30, 201, 0)])
def test_ac8_a_consumption_waits_for_a_correction(
    overlap, stock_mess, admin, mess, rice, store_stock, mess_stock, eaten, status, left
):
    """The correction stops between its two rows, when the mess has nothing for a moment."""
    [row] = stock_mess({rice: 40})
    body = correction(replacement={"quantity": "30"})

    results = overlap(
        services,
        "_add",
        lambda: post(admin, f"{MOVEMENTS}{row['id']}/correct/", body),
        lambda: post(mess, CONSUMPTION, entry({rice: eaten})),
    )

    assert codes(results) == [201, status]
    if status == 400:
        assert results[1].json() == {"rows": {"0": {"quantity": ["Only 30 kg in stock."]}}}
    assert (store_stock(), mess_stock()) == ({"Rice": 10}, {"Rice": left} if left else {})


def test_ac5_two_consumption_entries_for_one_date(
    overlap, stock_mess, mess, mess_manager, rice, mess_stock
):
    stock_mess({rice: 40})
    second_tab = client_for(mess_manager)

    results = overlap(
        services,
        "_lock_items",
        lambda: post(mess, CONSUMPTION, entry({rice: 10})),
        lambda: post(second_tab, CONSUMPTION, entry({rice: 10})),
    )

    assert codes(results) == [201, 400]
    assert mess_stock() == {"Rice": 30}


# --- The same request twice ---


def test_the_same_request_id_twice_at_once_saves_once(
    overlap, store, store_manager, vendor, rice, store_stock
):
    second_tab = client_for(store_manager)
    body = entry({rice: 10}, vendor=vendor.pk)

    results = overlap(
        services,
        "_lock_items",
        lambda: post(store, RECEIPTS, body),
        lambda: post(second_tab, RECEIPTS, body),
    )

    assert codes(results) == [201, 200]
    assert results[0].json() == results[1].json()
    assert store_stock() == {"Rice": 10}
    assert StockRequest.objects.count() == 1


def test_the_second_request_saves_if_the_first_one_fails(
    overlap, monkeypatch, store, store_manager, vendor, rice, store_stock
):
    second_tab = client_for(store_manager)
    body = entry({rice: 10}, vendor=vendor.pk)
    # Django's test client also raises the exceptions of other threads.
    second_tab.raise_request_exception = False
    real_lock_active, calls = services._lock_active, []

    def fail_once(*args):
        calls.append(args)
        if len(calls) == 1:
            # The first request has locked its UUID and now waits for the second, then dies.
            services._lock_items([])
            raise RuntimeError("the server dies here")
        return real_lock_active(*args)

    monkeypatch.setattr(services, "_lock_active", fail_once)

    first, second = overlap(
        services,
        "_lock_items",
        lambda: post(store, RECEIPTS, body),
        lambda: post(second_tab, RECEIPTS, body),
    )

    assert isinstance(first, RuntimeError)
    assert second.status_code == 201
    assert store_stock() == {"Rice": 10}


# --- Lock order ---


def test_saves_with_the_items_in_another_order_do_not_deadlock(
    receive, store_manager, vendor, rice, dal, eggs, store_stock
):
    clients = [client_for(store_manager) for _ in range(4)]
    orders = [[rice, dal, eggs], [eggs, dal, rice], [dal, eggs, rice], [eggs, rice, dal]]
    rounds = 5

    for _ in range(rounds):
        results = at_once(
            *[
                lambda client=client, order=order: post(
                    client, RECEIPTS, entry(dict.fromkeys(order, 1), vendor=vendor.pk)
                )
                for client, order in zip(clients, orders, strict=True)
            ]
        )
        assert codes(results) == [201] * 4

    assert store_stock() == {"Rice": 4 * rounds, "Dal": 4 * rounds, "Eggs": 4 * rounds}


def test_an_admin_issues_to_a_mess_while_its_manager_is_activated(
    overlap, receive, admin, mess_b, rice
):
    """The issue holds the mess and needs the row of its Admin at commit; the activation holds
    the rows of the Admins and needs the mess."""
    receive({rice: 10})
    manager = make_user("mess.b", role=User.Role.MESS_MANAGER, mess=mess_b, is_active=False)
    second_admin = client_for(make_user("admin2"))

    results = overlap(
        services,
        "_lock_items",
        lambda: post(admin, ISSUES, entry({rice: 1}, mess=mess_b.pk)),
        lambda: post(second_admin, f"{USERS}{manager.pk}/activate/"),
    )

    assert codes(results) == [201, 200]


# --- A mess or a vendor is switched off at the same moment ---


def test_an_issue_waits_for_a_mess_that_is_switched_off_and_is_refused(
    overlap, receive, store, admin, mess_b, rice, store_stock
):
    receive({rice: 10})

    results = overlap(
        catalog_services,
        "record_event",
        lambda: admin.patch(f"/api/messes/{mess_b.pk}/", {"is_active": False}, format="json"),
        lambda: post(store, ISSUES, entry({rice: 1}, mess=mess_b.pk)),
    )

    assert codes(results) == [200, 400]
    assert results[1].json() == {"mess": ["This mess is inactive."]}
    assert store_stock() == {"Rice": 10}


def test_a_receipt_waits_for_a_vendor_that_is_switched_off_and_is_refused(
    overlap, store, admin, vendor, rice, store_stock
):
    results = overlap(
        catalog_services,
        "record_event",
        lambda: admin.patch(f"/api/vendors/{vendor.pk}/", {"is_active": False}, format="json"),
        lambda: post(store, RECEIPTS, entry({rice: 1}, vendor=vendor.pk)),
    )

    assert codes(results) == [200, 400]
    assert results[1].json() == {"vendor": ["This vendor is inactive."]}
    assert store_stock() == {}


# --- The two catalog rules against a movement that is saved at the same moment ---


def test_a_unit_change_waits_for_the_first_movement_and_is_refused(
    overlap, store, admin, vendor, rice, eggs
):
    results = overlap(
        services,
        "_lock_items",
        lambda: post(store, RECEIPTS, entry({rice: "1.5"}, vendor=vendor.pk)),
        lambda: admin.patch(f"/api/items/{rice.pk}/", {"unit": eggs.unit_id}, format="json"),
    )

    assert codes(results) == [201, 400]
    assert list(results[1].json()) == ["unit"]
    assert Item.objects.get(pk=rice.pk).unit_id == rice.unit_id


def test_the_first_movement_waits_for_a_unit_change_and_uses_the_new_unit(
    overlap, store, admin, vendor, rice, eggs
):
    results = overlap(
        catalog_services,
        "record_event",
        lambda: admin.patch(f"/api/items/{rice.pk}/", {"unit": eggs.unit_id}, format="json"),
        lambda: post(store, RECEIPTS, entry({rice: "1.5"}, vendor=vendor.pk)),
    )

    assert codes(results) == [200, 400]
    assert "whole number" in results[1].json()["rows"]["0"]["quantity"][0]
    assert not StockMovement.objects.exists()


def test_whole_numbers_only_waits_for_a_decimal_movement_and_is_refused(
    overlap, store, store_manager, vendor, rice
):
    second_tab = client_for(store_manager)
    url = f"/api/units/{rice.unit_id}/"

    results = overlap(
        services,
        "_whole_number_units",
        lambda: post(store, RECEIPTS, entry({rice: "1.5"}, vendor=vendor.pk)),
        lambda: second_tab.patch(url, {"allows_decimal": False}, format="json"),
    )

    assert codes(results) == [201, 400]
    assert list(results[1].json()) == ["allows_decimal"]
    assert Unit.objects.get(pk=rice.unit_id).allows_decimal is True


def test_a_decimal_movement_waits_for_whole_numbers_only_and_is_refused(
    overlap, store, store_manager, vendor, rice
):
    second_tab = client_for(store_manager)
    url = f"/api/units/{rice.unit_id}/"

    results = overlap(
        catalog_services,
        "record_event",
        lambda: second_tab.patch(url, {"allows_decimal": False}, format="json"),
        lambda: post(store, RECEIPTS, entry({rice: "1.5"}, vendor=vendor.pk)),
    )

    assert codes(results) == [200, 400]
    assert "whole number" in results[1].json()["rows"]["0"]["quantity"][0]
    assert not StockMovement.objects.exists()
