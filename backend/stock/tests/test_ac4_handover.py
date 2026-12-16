"""AC4: a handover counts for the receiver only after the confirmation, and only the Admin
resolves a dispute. Also flow 5 (returns), which works the same way in the other direction."""

from uuid import uuid4

import pytest

from stock import services
from stock.models import MovementEvent, StockMovement, StockRequest
from stock.tests.helpers import MOVEMENTS, RETURNS, STOCK, entry, post, save

pytestmark = pytest.mark.django_db


def loss(received, note="driver confirms the loss"):
    return {"request_id": str(uuid4()), "received_quantity": str(received), "note": note}


def detail(client, issue_url):
    return client.get(MOVEMENTS + issue_url.rstrip("/").rsplit("/", 1)[1] + "/").json()


# --- Accept ---


def test_ac4_mess_stock_rises_only_after_accept(
    receive, send, mess, mess_manager, mess_a, rice, store_stock, mess_stock
):
    receive({rice: 100})
    [row] = send(mess_a, {rice: 40})
    assert mess_stock() == {}

    body = post(mess, f"{STOCK}issues/{row['id']}/accept/", expect=200).json()

    assert body["status"] == "ACCEPTED"
    assert [event["actor"] for event in body["events"]] == [mess_manager.pk]
    assert mess_stock() == {"Rice": 40}
    assert store_stock() == {"Rice": 60}


def test_ac4_an_issue_can_be_accepted_once(stock_mess, mess, rice, mess_stock):
    [row] = stock_mess({rice: 40})

    post(mess, f"{STOCK}issues/{row['id']}/accept/", expect=400)

    assert mess_stock() == {"Rice": 40}
    assert MovementEvent.objects.count() == 1


# --- Dispute ---


def test_ac4_a_disputed_issue_is_in_neither_stock(disputed, admin, store_stock, mess_stock):
    body = detail(admin, disputed)

    assert body["status"] == "DISPUTED"
    assert body["events"][0]["note"] == "received 50 kg, not 60 kg"
    assert store_stock() == {"Rice": 40}
    assert mess_stock() == {}


@pytest.mark.parametrize("body", [{}, {"note": ""}, {"note": "   "}])
def test_ac4_a_dispute_needs_a_note(receive, send, mess, mess_a, rice, body):
    receive({rice: 10})
    [row] = send(mess_a, {rice: 4})

    assert "note" in post(mess, f"{STOCK}issues/{row['id']}/dispute/", body, expect=400).json()
    assert StockMovement.objects.get(pk=row["id"]).status == "PENDING"


def test_ac4_an_accepted_issue_cannot_be_disputed(stock_mess, mess, rice, mess_stock):
    [row] = stock_mess({rice: 40})

    post(mess, f"{STOCK}issues/{row['id']}/dispute/", {"note": "late"}, expect=400)

    assert mess_stock() == {"Rice": 40}


def test_ac4_admin_cancel_returns_the_full_quantity_to_the_store(
    disputed, admin, admin_user, store_stock, mess_stock
):
    body = post(admin, f"{disputed}resolve-cancel/", {"note": "store was wrong"}, expect=200).json()

    assert body["status"] == "CANCELLED"
    assert body["events"][-1]["actor"] == admin_user.pk
    assert body["events"][-1]["note"] == "store was wrong"
    assert store_stock() == {"Rice": 100}
    assert mess_stock() == {}


def test_ac4_admin_confirm_adds_the_full_quantity_to_the_mess(
    disputed, admin, store_stock, mess_stock
):
    body = post(admin, f"{disputed}resolve-confirm/", {"note": "mess was wrong"}, expect=200).json()

    assert body["status"] == "ACCEPTED"
    assert store_stock() == {"Rice": 40}
    assert mess_stock() == {"Rice": 60}


def test_ac4_resolve_as_loss(disputed, admin, store_stock, mess_stock):
    rows = post(admin, f"{disputed}resolve-loss/", loss(50), expect=201).json()["movements"]

    assert store_stock() == {"Rice": 40}  # 100 - 60 issued
    assert mess_stock() == {"Rice": 50}
    original = detail(admin, disputed)
    assert original["status"] == "CANCELLED"
    reissue, waste = rows
    assert (reissue["type"], reissue["quantity"]) == ("ISSUE", "50.000")
    assert reissue["status"] == "ACCEPTED"
    assert reissue["disputed_issue"] == original["id"]
    assert (waste["type"], waste["quantity"], waste["mess"]) == ("WASTE", "10.000", None)
    assert waste["reason"] == "lost in transit"
    assert waste["disputed_issue"] == original["id"]
    assert waste["note"] == "driver confirms the loss"


def test_ac4_resolve_as_loss_when_nothing_arrived(disputed, admin, store_stock, mess_stock):
    rows = post(admin, f"{disputed}resolve-loss/", loss(0), expect=201).json()["movements"]

    assert [(row["type"], row["quantity"]) for row in rows] == [("WASTE", "60.000")]
    assert store_stock() == {"Rice": 40}
    assert mess_stock() == {}


def test_ac4_resolve_as_loss_works_when_the_store_is_empty(
    disputed, admin, store, rice, mess_b, send, store_stock, mess_stock
):
    send(mess_b, {rice: 40})

    post(admin, f"{disputed}resolve-loss/", loss(50), expect=201)

    assert store_stock() == {}
    assert mess_stock() == {"Rice": 50}


@pytest.mark.parametrize("received", ["60", "61", "-1", "1.2345"])
def test_ac4_resolve_as_loss_refuses_a_wrong_quantity(disputed, admin, received, store_stock):
    errors = post(admin, f"{disputed}resolve-loss/", loss(received), expect=400).json()

    assert list(errors) == ["received_quantity"]
    assert detail(admin, disputed)["status"] == "DISPUTED"
    assert store_stock() == {"Rice": 40}


def test_ac4_resolve_as_loss_needs_a_whole_number_for_pieces(
    receive, send, mess, admin, mess_a, eggs
):
    receive({eggs: 30})
    [row] = send(mess_a, {eggs: 30})
    url = f"{STOCK}issues/{row['id']}/"
    post(mess, f"{url}dispute/", {"note": "broken"}, expect=200)

    errors = post(admin, f"{url}resolve-loss/", loss("12.5"), expect=400).json()

    assert "whole number" in errors["received_quantity"][0]


@pytest.mark.parametrize("failing_type", ["ISSUE", "WASTE"])
def test_ac4_resolve_as_loss_saves_everything_or_nothing(
    disputed, admin, monkeypatch, store_stock, mess_stock, failing_type
):
    real_add = services._add

    def add(request, **fields):
        row = real_add(request, **fields)
        if fields["type"] == failing_type:
            raise RuntimeError("the server dies here")
        return row

    monkeypatch.setattr(services, "_add", add)
    before = StockMovement.objects.count()
    body = loss(50)

    with pytest.raises(RuntimeError):
        post(admin, f"{disputed}resolve-loss/", body)

    assert detail(admin, disputed)["status"] == "DISPUTED"
    assert StockMovement.objects.count() == before
    assert MovementEvent.objects.count() == 1  # The dispute itself.
    assert not StockRequest.objects.filter(action="RESOLVE_LOSS").exists()
    assert store_stock() == {"Rice": 40}
    assert mess_stock() == {}

    # The same click works after the failure.
    monkeypatch.undo()
    post(admin, f"{disputed}resolve-loss/", body, expect=201)
    assert mess_stock() == {"Rice": 50}


def test_ac4_resolve_as_loss_twice_with_one_request_id(disputed, admin, store_stock, mess_stock):
    body = loss(50)
    first = post(admin, f"{disputed}resolve-loss/", body, expect=201).json()

    assert post(admin, f"{disputed}resolve-loss/", body, expect=200).json() == first
    post(admin, f"{disputed}resolve-loss/", loss(50), expect=400)
    assert store_stock() == {"Rice": 40}
    assert mess_stock() == {"Rice": 50}


RESOLVE = ["resolve-cancel", "resolve-confirm", "resolve-loss"]


@pytest.mark.parametrize("action", RESOLVE)
def test_ac4_only_the_admin_resolves_a_dispute(disputed, store, mess, admin, action):
    body = {**loss(50), "note": "let me"}

    for client in (store, mess):
        post(client, f"{disputed}{action}/", body, expect=403)
    post(store, f"{disputed}cancel/", body, expect=403)

    assert detail(admin, disputed)["status"] == "DISPUTED"


@pytest.mark.parametrize("action", RESOLVE)
def test_ac4_a_resolution_needs_a_note(disputed, admin, action):
    errors = post(admin, f"{disputed}{action}/", {**loss(50), "note": " "}, expect=400).json()

    assert list(errors) == ["note"]


@pytest.mark.parametrize("action", RESOLVE)
def test_ac4_an_issue_that_is_not_disputed_cannot_be_resolved(
    receive, send, admin, mess_a, rice, action, store_stock
):
    receive({rice: 10})
    [row] = send(mess_a, {rice: 4})

    post(admin, f"{STOCK}issues/{row['id']}/{action}/", loss(1), expect=400)

    assert store_stock() == {"Rice": 6}


@pytest.mark.parametrize("outcome", RESOLVE)
def test_ac4_nobody_changes_a_dispute_after_the_resolution(
    disputed, admin, store, mess, outcome, store_stock, mess_stock
):
    post(admin, f"{disputed}{outcome}/", loss(50))
    stock = store_stock(), mess_stock()

    post(mess, f"{disputed}accept/", expect=400)
    post(mess, f"{disputed}dispute/", {"note": "again"}, expect=400)
    post(store, f"{disputed}cancel/", expect=400)
    for action in RESOLVE:
        post(admin, f"{disputed}{action}/", loss(50), expect=400)

    assert (store_stock(), mess_stock()) == stock


# --- Returns ---


@pytest.fixture
def returned(stock_mess, mess, rice):
    """Mess A had 40 kg and sent 15 kg back."""
    stock_mess({rice: 40})
    [row] = save(mess, RETURNS, {rice: 15})
    assert row["status"] == "PENDING"
    return f"{STOCK}returns/{row['id']}/"


def test_return_leaves_the_mess_at_once_and_enters_the_store_after_accept(
    returned, store, store_stock, mess_stock
):
    assert mess_stock() == {"Rice": 25}
    assert store_stock() == {}

    post(store, f"{returned}accept/", expect=200)

    assert mess_stock() == {"Rice": 25}
    assert store_stock() == {"Rice": 15}


def test_return_above_the_mess_stock_is_refused(stock_mess, mess, rice, mess_stock):
    stock_mess({rice: 40})

    errors = post(mess, RETURNS, entry({rice: 41}), expect=400).json()

    assert errors == {"rows": {"0": {"quantity": ["Only 40 kg in stock."]}}}
    assert mess_stock() == {"Rice": 40}


def test_the_mess_can_cancel_a_pending_return(returned, mess, store, store_stock, mess_stock):
    post(mess, f"{returned}cancel/", expect=200)

    assert mess_stock() == {"Rice": 40}
    post(store, f"{returned}accept/", expect=400)
    assert store_stock() == {}


def test_a_disputed_return_is_resolved_by_the_admin_only(
    returned, mess, store, admin, store_stock, mess_stock
):
    post(store, f"{returned}dispute/", expect=400)
    post(store, f"{returned}dispute/", {"note": "only 12 kg came"}, expect=200)
    assert (store_stock(), mess_stock()) == ({}, {"Rice": 25})

    post(mess, f"{returned}cancel/", expect=403)
    for client in (mess, store):
        post(client, f"{returned}resolve-cancel/", {"note": "x"}, expect=403)
        post(client, f"{returned}resolve-confirm/", {"note": "x"}, expect=403)

    post(admin, f"{returned}resolve-cancel/", {"note": "mess miscounted"}, expect=200)
    assert (store_stock(), mess_stock()) == ({}, {"Rice": 40})


def test_the_admin_can_confirm_a_disputed_return(returned, store, admin, store_stock, mess_stock):
    post(store, f"{returned}dispute/", {"note": "only 12 kg came"}, expect=200)

    post(admin, f"{returned}resolve-confirm/", {"note": "15 kg found"}, expect=200)

    assert (store_stock(), mess_stock()) == ({"Rice": 15}, {"Rice": 25})


def test_resolve_as_loss_is_for_issues_only(returned, store, admin):
    post(store, f"{returned}dispute/", {"note": "only 12 kg came"}, expect=200)
    pk = returned.rstrip("/").rsplit("/", 1)[1]

    post(admin, f"{returned}resolve-loss/", loss(12), expect=404)
    post(admin, f"{STOCK}issues/{pk}/resolve-loss/", loss(12), expect=404)
