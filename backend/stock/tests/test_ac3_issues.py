"""AC3: an issue lowers the store stock at once, never below zero, and only that mess sees it."""

import pytest

from stock.models import StockMovement
from stock.tests.helpers import ISSUES, MOVEMENTS, STOCK, entry, post

pytestmark = pytest.mark.django_db


def test_ac3_issue_lowers_the_store_at_once_and_is_pending_for_that_mess_only(
    receive, send, mess, other_mess, mess_a, rice, store_stock, mess_stock
):
    receive({rice: 100})

    [row] = send(mess_a, {rice: 40})

    assert row["status"] == "PENDING"
    assert store_stock() == {"Rice": 60}
    assert mess_stock() == {}
    pending = {"type": "ISSUE", "status": "PENDING"}
    assert [r["id"] for r in mess.get(MOVEMENTS, pending).json()["results"]] == [row["id"]]
    assert other_mess.get(MOVEMENTS, pending).json()["results"] == []


def test_ac3_issue_of_exactly_the_stock_works(receive, send, mess_a, rice, store_stock):
    receive({rice: "10.125"})

    send(mess_a, {rice: "10.125"})

    assert store_stock() == {}


def test_ac3_issue_above_the_store_stock_is_refused_on_the_right_row(
    receive, store, mess_a, rice, dal, store_stock
):
    receive({rice: 10, dal: 10})

    body = entry({rice: 5, dal: "10.001"}, mess=mess_a.pk)
    errors = post(store, ISSUES, body, expect=400).json()

    assert errors == {"rows": {"1": {"quantity": ["Only 10 kg in stock."]}}}
    assert store_stock() == {"Rice": 10, "Dal": 10}


def test_ac3_issue_of_an_item_without_stock_is_refused(store, mess_a, rice):
    errors = post(store, ISSUES, entry({rice: 1}, mess=mess_a.pk), expect=400).json()

    assert errors == {"rows": {"0": {"quantity": ["Only 0 kg in stock."]}}}


def test_ac3_stock_of_other_issues_is_not_available_again(receive, store, send, mess_a, rice):
    receive({rice: 10})
    send(mess_a, {rice: 8})  # Still pending, but out of the store.

    post(store, ISSUES, entry({rice: 3}, mess=mess_a.pk), expect=400)


def test_ac3_issue_needs_an_active_item_and_mess(receive, store, mess_a, rice):
    receive({rice: 10})
    rice.is_active = False
    rice.save()
    errors = post(store, ISSUES, entry({rice: 1}, mess=mess_a.pk), expect=400).json()
    assert errors == {"rows": {"0": {"item": ["This item is inactive."]}}}

    mess_a.is_active = False
    mess_a.save()
    errors = post(store, ISSUES, entry({rice: 1}, mess=mess_a.pk), expect=400).json()
    assert errors == {"mess": ["This mess is inactive."]}


def test_ac3_cancelling_a_pending_issue_returns_the_stock(
    receive, send, store, store_manager, mess, mess_a, rice, store_stock, mess_stock
):
    receive({rice: 10})
    [row] = send(mess_a, {rice: 4})

    body = post(store, f"{STOCK}issues/{row['id']}/cancel/", expect=200).json()

    assert body["status"] == "CANCELLED"
    [event] = body["events"]
    assert (event["from_status"], event["to_status"]) == ("PENDING", "CANCELLED")
    assert event["actor"] == store_manager.pk
    assert store_stock() == {"Rice": 10}
    # It is final: the mess cannot accept it any more.
    post(mess, f"{STOCK}issues/{row['id']}/accept/", expect=400)
    assert mess_stock() == {}


def test_ac3_an_issue_row_is_never_added_for_the_mess(receive, send, mess_a, rice):
    receive({rice: 10})
    send(mess_a, {rice: 4})

    assert StockMovement.objects.filter(type="ISSUE").count() == 1


def test_ac3_the_admin_cannot_issue(receive, admin, mess_a, rice, store_stock):
    receive({rice: 10})

    post(admin, ISSUES, entry({rice: 4}, mess=mess_a.pk), expect=403)

    assert store_stock() == {"Rice": 10}
