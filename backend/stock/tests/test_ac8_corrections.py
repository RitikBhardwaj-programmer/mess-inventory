"""AC8: a correction never edits a row. It adds a reversal and, if wanted, a new row."""

from decimal import Decimal
from uuid import uuid4

import pytest

from stock import services
from stock.models import StockMovement
from stock.tests.helpers import (
    ADJUSTMENTS,
    CONSUMPTION,
    ISSUES,
    MOVEMENTS,
    RETURNS,
    STOCK,
    WASTAGE,
    correction,
    days_ago,
    post,
    save,
)

pytestmark = pytest.mark.django_db


def correct(client, row, replacement=None, expect=201, **fields):
    body = correction(replacement=replacement, **fields)
    return post(client, f"{MOVEMENTS}{row['id']}/correct/", body, expect=expect).json()


def all_columns(pk):
    return StockMovement.objects.filter(pk=pk).values().get()


def test_ac8_correct_adds_a_reversal_and_a_new_row_and_keeps_the_old_one(
    receive, store, store_manager, vendor, rice, store_stock
):
    [old] = receive({rice: 100}, invoice_no="INV-7", date=days_ago(2))
    before = all_columns(old["id"])

    body = correct(store, old, {"quantity": "90"}, note="read the bill again")
    reversal, new = body["movements"]

    assert all_columns(old["id"]) == before
    assert StockMovement.objects.count() == 3
    assert store_stock() == {"Rice": 90}
    assert (reversal["type"], reversal["reverses"]) == ("REVERSAL", old["id"])
    assert (reversal["quantity"], reversal["date"]) == ("100.000", days_ago(2))
    assert reversal["reason"] == "typing mistake"
    assert reversal["created_by"] == store_manager.pk
    # Fields that did not change come from the old row.
    assert (new["type"], new["quantity"], new["date"]) == ("RECEIPT", "90.000", days_ago(2))
    assert (new["vendor"], new["invoice_no"]) == (vendor.pk, "INV-7")
    assert new["note"] == "read the bill again"
    shown = store.get(f"{MOVEMENTS}{old['id']}/").json()
    assert shown["reversed_by"] == reversal["id"]


def test_ac8_correct_without_a_replacement_only_reverses(receive, store, rice, store_stock):
    receive({rice: 10})
    [twice] = receive({rice: 10})

    body = correct(store, twice, None)

    assert [row["type"] for row in body["movements"]] == ["REVERSAL"]
    assert store_stock() == {"Rice": 10}


def test_ac8_the_client_must_say_that_there_is_no_replacement(receive, store, rice, store_stock):
    [row] = receive({rice: 10})
    body = correction()
    del body["replacement"]

    errors = post(store, f"{MOVEMENTS}{row['id']}/correct/", body, expect=400).json()
    assert list(errors) == ["replacement"]
    correct(store, row, {}, expect=400)
    assert store_stock() == {"Rice": 10}


@pytest.mark.parametrize("reason", ["", "  ", None])
def test_ac8_a_correction_needs_a_reason(receive, store, rice, reason):
    [row] = receive({rice: 10})

    assert list(correct(store, row, reason=reason, expect=400)) == ["reason"]


def test_ac8_a_row_can_be_corrected_once(receive, store, rice, store_stock):
    receive({rice: 50})
    [row] = receive({rice: 10})
    correct(store, row)

    assert "already corrected" in correct(store, row, expect=400)["detail"]

    assert store_stock() == {"Rice": 50}


def test_ac8_a_reversal_cannot_be_corrected_but_the_new_row_can(
    receive, store, admin, rice, store_stock
):
    [row] = receive({rice: 10})
    reversal, new = correct(store, row, {"quantity": "12"})["movements"]

    for client in (store, admin):
        assert "reversal" in correct(client, reversal, expect=400)["detail"].lower()
    correct(store, new, {"quantity": "13"})

    assert store_stock() == {"Rice": 13}


def test_ac8_a_repeated_correction_with_one_request_id_counts_once(
    receive, store, rice, store_stock
):
    [row] = receive({rice: 10})
    url, body = f"{MOVEMENTS}{row['id']}/correct/", correction(replacement={"quantity": "12"})
    first = post(store, url, body, expect=201).json()

    assert post(store, url, body, expect=200).json() == first
    assert store_stock() == {"Rice": 12}


def test_ac8_a_request_id_is_bound_to_the_corrected_row(receive, store, rice, dal, store_stock):
    rows = receive({rice: 10, dal: 10})
    body = correction()
    post(store, f"{MOVEMENTS}{rows[0]['id']}/correct/", body, expect=201)

    errors = post(store, f"{MOVEMENTS}{rows[1]['id']}/correct/", body, expect=400).json()

    assert list(errors) == ["request_id"]
    assert store_stock() == {"Dal": 10}


def test_ac8_a_correction_that_makes_a_balance_negative_is_refused(
    receive, send, store, mess_a, rice, store_stock
):
    [row] = receive({rice: 100})
    send(mess_a, {rice: 80})

    assert "-80 kg" in correct(store, row, expect=400)["detail"]
    correct(store, row, {"quantity": "79.999"}, expect=400)
    assert store_stock() == {"Rice": 20}
    assert StockMovement.objects.filter(type="REVERSAL").count() == 0

    # Checked after both rows: 100 -> 90 is fine, although 80 are already gone.
    correct(store, row, {"quantity": "90"})
    assert store_stock() == {"Rice": 10}


def test_ac8_correct_to_another_item(receive, store, rice, dal, eggs, store_stock):
    [row] = receive({rice: 10})

    correct(store, row, {"item": dal.pk, "quantity": "4.5"})

    assert store_stock() == {"Dal": 4.5}
    [row] = receive({rice: "2.5"})
    errors = correct(store, row, {"item": eggs.pk}, expect=400)
    assert "whole number" in errors["replacement"]["quantity"][0]
    assert store_stock() == {"Dal": 4.5, "Rice": 2.5}


def test_ac8_correct_consumption(stock_mess, mess, rice, mess_stock):
    stock_mess({rice: 40})
    [row] = save(mess, CONSUMPTION, {rice: 10})

    _, new = correct(mess, row, {"quantity": "40"})["movements"]
    assert mess_stock() == {}
    correct(mess, new, {"quantity": "40.5"}, expect=400)
    correct(mess, new, {"quantity": "15"})

    assert mess_stock() == {"Rice": 25}


def test_ac8_corrected_consumption_still_has_one_row_per_date(stock_mess, mess, rice, mess_stock):
    stock_mess({rice: 40})
    save(mess, CONSUMPTION, {rice: 10}, date=days_ago(1))
    [row] = save(mess, CONSUMPTION, {rice: 5})

    errors = correct(mess, row, {"date": days_ago(1)}, expect=400)

    assert "already has a consumption entry" in errors["replacement"]["item"][0]
    assert mess_stock() == {"Rice": 25}


def test_ac8_correct_wastage_and_adjustment(receive, store, rice, store_stock):
    receive({rice: 10})
    [waste] = save(store, WASTAGE, [{"item": rice.pk, "quantity": "3", "reason": "rats"}])
    _, new = correct(store, waste, {"quantity": "2"})["movements"]
    assert new["reason"] == "rats"
    assert store_stock() == {"Rice": 8}

    row = {"item": rice.pk, "quantity": "1", "direction": "INCREASE", "reason": "count"}
    [adjustment] = save(store, ADJUSTMENTS, [row])
    _, new = correct(store, adjustment, {"direction": "DECREASE"})["movements"]
    assert (new["direction"], new["quantity"]) == ("DECREASE", "1.000")
    assert store_stock() == {"Rice": 7}


def test_ac8_reversing_an_increase_cannot_go_below_zero(receive, send, store, mess_a, rice):
    row = {"item": rice.pk, "quantity": "5", "direction": "INCREASE", "reason": "count"}
    [adjustment] = save(store, ADJUSTMENTS, [row])
    send(mess_a, {rice: 1})

    correct(store, adjustment, expect=400)


def test_ac8_admin_corrects_an_accepted_issue_at_both_locations(
    receive, stock_mess, admin, rice, store_stock, mess_stock
):
    receive({rice: 10})
    [row] = stock_mess({rice: 40})

    _, new = correct(admin, row, {"quantity": "30"})["movements"]

    assert new["status"] == "ACCEPTED"
    assert (store_stock(), mess_stock()) == ({"Rice": 20}, {"Rice": 30})


# The corrections of 40 kg that has partly been used. `left` is what the sender then has.
SAME_ITEM_AND_MESS = pytest.mark.parametrize(
    ("replacement", "left", "right"),
    [
        ({"quantity": "39"}, 11, 38),
        ({"quantity": "45"}, 5, 44),
        ({"date": days_ago(2)}, 10, 39),
        ({"date": days_ago(2), "quantity": "39"}, 11, 38),
    ],
)


@SAME_ITEM_AND_MESS
def test_ac8_the_admins_correction_of_a_partly_eaten_issue_counts_at_once(
    receive, stock_mess, admin, mess, rice, store_stock, mess_stock, replacement, left, right
):
    receive({rice: 10})
    [row] = stock_mess({rice: 40})
    save(mess, CONSUMPTION, {rice: 1})

    _, new = correct(admin, row, replacement)["movements"]

    assert new["status"] == "ACCEPTED"
    assert new["date"] == replacement.get("date", row["date"])
    assert (store_stock(), mess_stock()) == ({"Rice": left}, {"Rice": right})


@pytest.fixture
def returned(stock_mess, mess, store, rice):
    """Mess A got 50 kg, returned 40 kg, and the store accepted them."""
    stock_mess({rice: 50})
    [row] = save(mess, RETURNS, {rice: 40})
    post(store, f"{STOCK}returns/{row['id']}/accept/", expect=200)
    return row


@SAME_ITEM_AND_MESS
def test_ac8_the_admins_correction_of_a_partly_issued_return_counts_at_once(
    returned, send, admin, mess_b, rice, store_stock, mess_stock, replacement, left, right
):
    send(mess_b, {rice: 1})

    _, new = correct(admin, returned, replacement)["movements"]

    assert (new["type"], new["status"]) == ("RETURN", "ACCEPTED")
    assert new["date"] == replacement.get("date", returned["date"])
    assert (mess_stock(), store_stock()) == ({"Rice": left}, {"Rice": right})


def test_ac8_a_correction_cannot_take_back_what_the_mess_has_eaten(
    stock_mess, admin, mess, rice, store_stock, mess_stock
):
    [row] = stock_mess({rice: 40})
    save(mess, CONSUMPTION, {rice: 1})

    errors = correct(admin, row, {"quantity": "0.5"}, expect=400)

    assert errors == {"detail": "This would leave Rice in Mess A at -0.5 kg."}
    assert (store_stock(), mess_stock()) == ({}, {"Rice": 39})


def test_ac8_a_correction_cannot_issue_more_than_the_store_has(
    receive, stock_mess, admin, rice, store_stock, mess_stock
):
    receive({rice: 4})
    [row] = stock_mess({rice: 40})

    errors = correct(admin, row, {"quantity": "45"}, expect=400)

    assert errors == {"detail": "This would leave Rice in the store at -1 kg."}
    assert (store_stock(), mess_stock()) == ({"Rice": 4}, {"Rice": 40})


def test_ac8_a_corrected_return_is_checked_at_both_locations(
    returned, send, admin, mess_b, rice, store_stock, mess_stock
):
    send(mess_b, {rice: 1})

    errors = correct(admin, returned, {"quantity": "0.5"}, expect=400)
    assert errors == {"detail": "This would leave Rice in the store at -0.5 kg."}
    errors = correct(admin, returned, {"quantity": "51"}, expect=400)
    assert errors == {"detail": "This would leave Rice in Mess A at -1 kg."}

    assert (store_stock(), mess_stock()) == ({"Rice": 39}, {"Rice": 10})


def test_ac8_the_history_shows_that_the_admins_correction_accepted_the_row(
    stock_mess, admin, admin_user, mess, rice
):
    [row] = stock_mess({rice: 40})

    body = correct(admin, row, {"quantity": "39"}, reason="weighed again", note="with the store")
    new = body["movements"][1]

    shown = mess.get(f"{MOVEMENTS}{new['id']}/").json()
    [event] = shown["events"]
    assert event["actor"] == admin_user.pk
    assert (event["from_status"], event["to_status"]) == ("", "ACCEPTED")
    assert event["note"] == (
        f"Accepted by the Admin's correction of entry #{row['id']}: weighed again"
    )
    assert event["created_at"]
    assert (shown["created_by"], shown["note"]) == (admin_user.pk, "with the store")


def test_ac8_the_longest_reason_fits_in_the_history(stock_mess, admin, rice):
    [row] = stock_mess({rice: 40})

    _, new = correct(admin, row, {"quantity": "39"}, reason="x" * 200)["movements"]

    assert new["events"][0]["note"].endswith("x" * 200)


def test_ac8_another_item_or_mess_still_needs_acceptance(
    receive, stock_mess, admin, mess_a, mess_b, rice, dal, store_stock, mess_stock
):
    """The other side never confirmed this item, or never saw this issue at all."""
    receive({dal: 40})
    [to_dal, to_mess_b] = [stock_mess({rice: 40})[0] for _ in range(2)]

    _, new = correct(admin, to_dal, {"item": dal.pk, "quantity": "39"})["movements"]
    assert (new["status"], new["events"]) == ("PENDING", [])
    reversal, new = correct(admin, to_mess_b, {"mess": mess_b.pk})["movements"]
    assert (new["status"], new["events"]) == ("PENDING", [])
    assert (reversal["mess"], new["mess"]) == (mess_a.pk, mess_b.pk)

    assert (store_stock(), mess_stock(), mess_stock(mess_b)) == ({"Dal": 1, "Rice": 40}, {}, {})


def test_ac8_a_return_of_another_item_still_needs_acceptance(
    returned, stock_mess, admin, dal, store_stock, mess_stock
):
    stock_mess({dal: 40})

    _, new = correct(admin, returned, {"item": dal.pk})["movements"]

    assert (new["status"], new["events"]) == ("PENDING", [])
    assert (store_stock(), mess_stock()) == ({}, {"Rice": 50})


def test_ac8_naming_the_old_item_and_mess_is_no_change(stock_mess, admin, mess_a, rice):
    [row] = stock_mess({rice: 40})

    body = correct(admin, row, {"item": rice.pk, "mess": mess_a.pk, "quantity": "39"})

    assert body["movements"][1]["status"] == "ACCEPTED"


def test_ac8_a_repeated_correction_of_an_accepted_issue_counts_once(
    stock_mess, admin, rice, store_stock, mess_stock
):
    [row] = stock_mess({rice: 40})
    url, body = f"{MOVEMENTS}{row['id']}/correct/", correction(replacement={"quantity": "39"})
    first = post(admin, url, body, expect=201).json()

    assert post(admin, url, body, expect=200).json() == first
    assert (store_stock(), mess_stock()) == ({"Rice": 1}, {"Rice": 39})


def test_ac8_an_accepted_replacement_can_be_corrected_again(
    stock_mess, admin, mess, store, rice, store_stock, mess_stock
):
    [row] = stock_mess({rice: 40})
    save(mess, CONSUMPTION, {rice: 1})
    _, second = correct(admin, row, {"quantity": "39"})["movements"]

    assert "already corrected" in correct(admin, row, {"quantity": "38"}, expect=400)["detail"]
    for client in (store, mess):
        correct(client, second, {"quantity": "38"}, expect=403)
    _, third = correct(admin, second, {"quantity": "38"})["movements"]

    assert third["status"] == "ACCEPTED"
    assert (store_stock(), mess_stock()) == ({"Rice": 2}, {"Rice": 37})


def test_ac8_a_confirmed_dispute_is_corrected_at_once(
    disputed, admin, rice, store_stock, mess_stock
):
    """60 of 100 kg issued and disputed; the Admin confirmed the 60 kg."""
    row = post(admin, f"{disputed}resolve-confirm/", {"note": "60 sent"}, expect=200).json()

    _, new = correct(admin, row, {"quantity": "55"})["movements"]

    assert new["status"] == "ACCEPTED"
    assert (store_stock(), mess_stock()) == ({"Rice": 45}, {"Rice": 55})


def test_ac8_the_reissue_of_a_loss_is_corrected_at_once(
    disputed, admin, store, mess, rice, store_stock, mess_stock
):
    """60 of 100 kg issued, 50 arrived, 10 lost. The loss is its own row and does not follow."""
    body = {**correction(), "received_quantity": "50", "note": "lost"}
    reissue, waste = post(admin, f"{disputed}resolve-loss/", body, expect=201).json()["movements"]
    for client in (store, mess):
        correct(client, reissue, {"quantity": "48"}, expect=403)

    _, new = correct(admin, reissue, {"quantity": "48"})["movements"]

    assert (new["status"], new["disputed_issue"]) == ("ACCEPTED", None)
    assert admin.get(f"{MOVEMENTS}{waste['id']}/").json()["reversed_by"] is None
    assert (store_stock(), mess_stock()) == ({"Rice": 42}, {"Rice": 48})


def test_ac8_an_accepted_issue_that_is_eaten_cannot_be_reversed(
    stock_mess, mess, admin, rice, store_stock, mess_stock
):
    [row] = stock_mess({rice: 40})
    save(mess, CONSUMPTION, {rice: 1})

    assert "Mess A at -1 kg" in correct(admin, row, expect=400)["detail"]

    assert (store_stock(), mess_stock()) == ({}, {"Rice": 39})


def test_ac8_admin_corrects_an_accepted_return(
    stock_mess, mess, store, admin, rice, store_stock, mess_stock
):
    stock_mess({rice: 40})
    [row] = save(mess, RETURNS, {rice: 15})
    post(store, f"{STOCK}returns/{row['id']}/accept/", expect=200)

    correct(admin, row)

    assert (store_stock(), mess_stock()) == ({}, {"Rice": 40})


def test_ac8_only_an_accepted_handover_can_be_corrected(
    receive, send, disputed, store, admin, mess_a, rice, store_stock
):
    [pending] = send(mess_a, {rice: 5})
    [cancelled] = send(mess_a, {rice: 5})
    post(store, f"{STOCK}issues/{cancelled['id']}/cancel/", expect=200)
    disputed_id = int(disputed.rstrip("/").rsplit("/", 1)[1])

    for pk, word in (
        (pending["id"], "pending"),
        (cancelled["id"], "cancelled"),
        (disputed_id, "disputed"),
    ):
        assert word in correct(admin, {"id": pk}, expect=400)["detail"]
    assert store_stock() == {"Rice": 35}


def test_ac8_a_corrected_loss_stays_linked_to_its_dispute(disputed, admin, store, store_stock):
    body = {**correction(), "received_quantity": "50", "note": "lost"}
    rows = post(admin, f"{disputed}resolve-loss/", body, expect=201).json()["movements"]
    waste = rows[1]

    correct(store, waste, {"quantity": "8"}, expect=403)  # Part of the Admin's resolution.
    _, new = correct(admin, waste, {"quantity": "8"})["movements"]

    assert new["disputed_issue"] == waste["disputed_issue"]
    assert new["reason"] == "lost in transit"
    assert store_stock() == {"Rice": 42}


def test_ac8_fields_of_another_type_are_refused(receive, stock_mess, mess, store, vendor, rice):
    [receipt] = receive({rice: 10})
    assert list(correct(store, receipt, {"reason": "x"}, expect=400)["replacement"]) == ["reason"]
    stock_mess({rice: 10})
    [eaten] = save(mess, CONSUMPTION, {rice: 1})
    errors = correct(mess, eaten, {"vendor": vendor.pk}, expect=400)
    assert list(errors["replacement"]) == ["vendor"]


def test_ac8_a_correction_keeps_an_inactive_item_but_cannot_choose_one(
    receive, store, vendor, rice, dal, store_stock
):
    [row] = receive({rice: 10})
    for instance in (rice, dal, vendor):
        instance.is_active = False
        instance.save()

    errors = correct(store, row, {"item": dal.pk}, expect=400)
    assert errors == {"replacement": {"item": ["This item is inactive."]}}
    correct(store, row, {"quantity": "8"})

    assert store_stock() == {"Rice": 8}


def test_ac8_a_correction_cannot_choose_an_inactive_vendor_or_mess(
    receive, stock_mess, store, admin, vendor, mess_b, rice
):
    from catalog.tests.helpers import make_vendor

    closed = make_vendor("Closed Traders", is_active=False)
    [row] = receive({rice: 10})
    assert list(correct(store, row, {"vendor": closed.pk}, expect=400)) == ["vendor"]

    [issue] = stock_mess({rice: 10})
    mess_b.is_active = False
    mess_b.save()
    assert list(correct(admin, issue, {"mess": mess_b.pk}, expect=400)) == ["mess"]


# --- Who may correct ---


def test_ac8_who_may_correct_which_row(
    receive, stock_mess, store, mess, admin, admin_user, mess_a, rice, store_stock, mess_stock
):
    [issue] = stock_mess({rice: 40})
    receive({rice: 10})
    [eaten] = save(mess, CONSUMPTION, {rice: 1})
    [mess_waste] = save(mess, WASTAGE, [{"item": rice.pk, "quantity": "1", "reason": "spoiled"}])
    # No API makes a mess adjustment any more, but older rows (from the Admin) exist.
    adjust = {"item": rice, "quantity": Decimal("1"), "direction": "DECREASE", "reason": "count"}
    data = {"request_id": uuid4(), "date": services.today(), "note": "", "rows": [adjust]}
    movements, _ = services.adjust(admin_user, mess_a, data)
    mess_adjustment = {"id": movements[0].pk}
    [returned] = save(mess, RETURNS, {rice: 1})
    post(store, f"{STOCK}returns/{returned['id']}/accept/", expect=200)
    before = StockMovement.objects.count()

    correct(store, issue, expect=403)  # Confirmed by both sides.
    correct(store, returned, expect=403)
    correct(store, eaten, expect=404)  # The store does not see rows inside a mess.
    correct(store, mess_waste, expect=404)
    correct(mess, issue, expect=403)
    correct(mess, returned, expect=403)
    correct(mess, mess_adjustment, expect=403)
    assert StockMovement.objects.count() == before

    correct(mess, eaten)
    correct(mess, mess_waste)
    correct(admin, mess_adjustment)
    correct(admin, returned)
    assert (store_stock(), mess_stock()) == ({"Rice": 10}, {"Rice": 40})


def test_ac8_no_endpoint_edits_or_deletes_a_row(receive, admin, store, rice):
    [row] = receive({rice: 10})

    for client, url in ((admin, f"{MOVEMENTS}{row['id']}/"), (admin, MOVEMENTS), (store, ISSUES)):
        assert client.put(url, {}, format="json").status_code == 405
        assert client.patch(url, {"quantity": "1"}, format="json").status_code == 405
        assert client.delete(url).status_code == 405
