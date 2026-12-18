"""AC5: daily consumption, never above the mess stock. Also flow 6: wastage and adjustment."""

import pytest

from stock.models import StockMovement
from stock.tests.helpers import (
    ADJUSTMENTS,
    CONSUMPTION,
    MOVEMENTS,
    RETURNS,
    STOCK,
    WASTAGE,
    correction,
    days_ago,
    entry,
    post,
    save,
)

pytestmark = pytest.mark.django_db


def test_ac5_consumption_of_several_items_lowers_the_mess_stock(
    stock_mess, mess, mess_a, rice, eggs, mess_stock, store_stock
):
    stock_mess({rice: 40, eggs: 30})

    rows = save(mess, CONSUMPTION, {rice: "12.5", eggs: 30})

    assert [(row["type"], row["mess"]) for row in rows] == [("CONSUME", mess_a.pk)] * 2
    assert mess_stock() == {"Rice": 27.5}
    assert store_stock() == {}


def test_ac5_consumption_above_the_mess_stock_is_refused(
    stock_mess, receive, mess, rice, eggs, mess_stock
):
    stock_mess({rice: 40, eggs: 30})
    receive({rice: 500})  # The store's stock does not help the mess.

    errors = post(mess, CONSUMPTION, entry({eggs: 1, rice: "40.001"}), expect=400).json()

    assert errors == {"rows": {"1": {"quantity": ["Only 40 kg in stock."]}}}
    assert mess_stock() == {"Rice": 40, "Eggs": 30}


def test_ac5_a_pending_issue_cannot_be_consumed(receive, send, mess, mess_a, rice):
    receive({rice: 10})
    send(mess_a, {rice: 10})

    errors = post(mess, CONSUMPTION, entry({rice: 1}), expect=400).json()

    assert errors == {"rows": {"0": {"quantity": ["Only 0 kg in stock."]}}}


def test_ac5_one_consumption_row_per_item_and_date(stock_mess, mess, rice, dal, mess_stock):
    stock_mess({rice: 40, dal: 5})
    save(mess, CONSUMPTION, {rice: 10})

    errors = post(mess, CONSUMPTION, entry({dal: 1, rice: 10}), expect=400).json()

    assert "already has a consumption entry" in errors["rows"]["1"]["item"][0]
    assert mess_stock() == {"Rice": 30, "Dal": 5}
    save(mess, CONSUMPTION, {rice: 10}, date=days_ago(1))  # Another date is fine.
    assert mess_stock() == {"Rice": 20, "Dal": 5}


def test_ac5_two_messes_can_consume_the_same_item_on_one_date(
    stock_mess, receive, send, mess, other_mess, mess_b, rice, mess_stock
):
    stock_mess({rice: 40})
    receive({rice: 20})
    [row] = send(mess_b, {rice: 20})
    post(other_mess, f"{STOCK}issues/{row['id']}/accept/", expect=200)

    save(mess, CONSUMPTION, {rice: 10})
    save(other_mess, CONSUMPTION, {rice: 5})

    assert mess_stock() == {"Rice": 30}
    assert mess_stock(mess_b) == {"Rice": 15}


def test_ac5_a_corrected_consumption_frees_the_date(stock_mess, mess, rice, mess_stock):
    stock_mess({rice: 40})
    [row] = save(mess, CONSUMPTION, {rice: 10})
    post(mess, f"{MOVEMENTS}{row['id']}/correct/", correction(), expect=201)

    save(mess, CONSUMPTION, {rice: 12})

    assert mess_stock() == {"Rice": 28}


def test_ac5_the_admin_cannot_enter_consumption(stock_mess, admin, mess_a, rice, mess_stock):
    stock_mess({rice: 40})

    post(admin, CONSUMPTION, entry({rice: 10}, mess=mess_a.pk), expect=403)

    assert mess_stock() == {"Rice": 40}


# --- Inactive items with stock left ---


def test_an_inactive_item_can_be_used_up(
    stock_mess, receive, store, mess, rice, mess_stock, store_stock
):
    stock_mess({rice: 40})
    receive({rice: 10})
    rice.is_active = False
    rice.save()

    save(mess, CONSUMPTION, {rice: 10})
    save(mess, RETURNS, {rice: 10})
    save(mess, WASTAGE, [{"item": rice.pk, "quantity": "5", "reason": "spoiled"}])
    row = {"item": rice.pk, "quantity": "10", "direction": "DECREASE", "reason": "count"}
    save(store, ADJUSTMENTS, [row])

    assert mess_stock() == {"Rice": 15}  # Still shown, although it is inactive.
    assert store_stock() == {}


# --- Wastage and adjustment ---


def test_wastage_lowers_only_the_stock_of_its_location(
    stock_mess, receive, store, mess, admin, mess_a, rice, mess_stock, store_stock
):
    stock_mess({rice: 40})
    receive({rice: 10})

    def rows(quantity, reason):
        return [{"item": rice.pk, "quantity": quantity, "reason": reason}]

    [row] = save(store, WASTAGE, rows("1", "rats"))
    assert (row["type"], row["mess"], row["reason"]) == ("WASTE", None, "rats")
    [row] = save(mess, WASTAGE, rows("2", "spoiled"))
    assert (row["type"], row["mess"], row["reason"]) == ("WASTE", mess_a.pk, "spoiled")
    assert (store_stock(), mess_stock()) == ({"Rice": 9}, {"Rice": 38})

    post(admin, WASTAGE, entry(rows("3", "fire"), mess=None), expect=403)
    post(admin, WASTAGE, entry(rows("4", "fire"), mess=mess_a.pk), expect=403)
    assert (store_stock(), mess_stock()) == ({"Rice": 9}, {"Rice": 38})


def test_adjustment_goes_both_ways(stock_mess, store, admin, mess_a, rice, mess_stock, store_stock):
    stock_mess({rice: 40})

    def rows(direction, quantity):
        reason = "physical count difference"
        return [{"item": rice.pk, "quantity": quantity, "direction": direction, "reason": reason}]

    save(store, ADJUSTMENTS, rows("INCREASE", "7"))
    save(store, ADJUSTMENTS, rows("DECREASE", "2"))
    assert (store_stock(), mess_stock()) == ({"Rice": 5}, {"Rice": 40})

    errors = post(store, ADJUSTMENTS, entry(rows("DECREASE", "5.001")), expect=400).json()
    assert errors == {"rows": {"0": {"quantity": ["Only 5 kg in stock."]}}}


def test_nobody_adjusts_the_stock_of_a_mess(
    stock_mess, store, mess, admin, mess_a, rice, mess_stock
):
    """User decision 2026-12-18: mess stock changes only by issues, returns, consumption, wastage
    and corrections."""
    stock_mess({rice: 40})
    rows = [{"item": rice.pk, "quantity": "2", "direction": "DECREASE", "reason": "count"}]

    for client in (store, mess, admin):
        post(client, ADJUSTMENTS, entry(rows, mess=mess_a.pk), expect=403)
    assert mess_stock() == {"Rice": 40}


def test_wastage_above_the_stock_is_refused(receive, store, rice, store_stock):
    receive({rice: 10})
    rows = [{"item": rice.pk, "quantity": "11", "reason": "rats"}]

    post(store, WASTAGE, entry(rows), expect=400)

    assert store_stock() == {"Rice": 10}


@pytest.mark.parametrize("url", [WASTAGE, ADJUSTMENTS])
def test_wastage_and_adjustment_need_a_reason(receive, store, rice, url):
    receive({rice: 10})

    for reason in ({}, {"reason": ""}, {"reason": "  "}):
        rows = [{"item": rice.pk, "quantity": "1", "direction": "DECREASE", **reason}]
        errors = post(store, url, entry(rows), expect=400).json()
        assert list(errors["rows"]["0"]) == ["reason"]


def test_adjustment_needs_a_direction(receive, store, rice):
    receive({rice: 10})
    for direction in ({}, {"direction": ""}, {"direction": "UP"}):
        rows = [{"item": rice.pk, "quantity": "1", "reason": "count", **direction}]
        errors = post(store, ADJUSTMENTS, entry(rows), expect=400).json()
        assert list(errors["rows"]["0"]) == ["direction"]


@pytest.mark.parametrize("url", [WASTAGE, ADJUSTMENTS])
def test_the_admin_cannot_waste_or_adjust_anywhere(receive, admin, rice, url):
    receive({rice: 10})
    rows = [{"item": rice.pk, "quantity": "1", "direction": "DECREASE", "reason": "count"}]

    post(admin, url, entry(rows), expect=403)
    post(admin, url, entry(rows, mess=None), expect=403)
    assert StockMovement.objects.count() == 1


@pytest.mark.parametrize("url", [RETURNS, CONSUMPTION])
def test_whole_numbers_for_units_without_decimals(stock_mess, mess, eggs, url):
    stock_mess({eggs: 30})

    errors = post(mess, url, entry({eggs: "1.5"}), expect=400).json()

    assert "whole number" in errors["rows"]["0"]["quantity"][0]
