"""AC11: no future date; at most 3 days back. The Admin makes no entries; only an Admin
correction can reach an older date, with a note."""

from datetime import UTC, datetime, timedelta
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
    RECEIPTS,
    RETURNS,
    WASTAGE,
    correction,
    days_ago,
    entry,
    post,
    save,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def entries(stock_mess, receive, vendor, mess_a, rice):
    """Each entry type: URL, the fields for its normal role and those for the Admin."""
    stock_mess({rice: 40})
    receive({rice: 40})
    plain = [{"item": rice.pk, "quantity": "1"}]
    with_reason = [{**plain[0], "reason": "count", "direction": "DECREASE"}]
    return {
        "receipt": (RECEIPTS, plain, {"vendor": vendor.pk}, {"vendor": vendor.pk}),
        "issue": (ISSUES, plain, {"mess": mess_a.pk}, {"mess": mess_a.pk}),
        "return": (RETURNS, plain, {}, {"mess": mess_a.pk}),
        "consumption": (CONSUMPTION, plain, {}, {"mess": mess_a.pk}),
        "store wastage": (WASTAGE, with_reason, {}, {"mess": None}),
        "mess wastage": (WASTAGE, with_reason, {}, {"mess": mess_a.pk}),
        "adjustment": (ADJUSTMENTS, with_reason, {}, {"mess": None}),
    }


KINDS = {
    "receipt": "store",
    "issue": "store",
    "return": "mess",
    "consumption": "mess",
    "store wastage": "store",
    "mess wastage": "mess",
    "adjustment": "store",
}


@pytest.mark.parametrize("kind", KINDS)
def test_ac11_managers_can_backdate_3_days_and_no_more(request, entries, kind):
    client = request.getfixturevalue(KINDS[kind])
    url, rows, fields, _ = entries[kind]

    save(client, url, rows, date=days_ago(3), **fields)
    before = StockMovement.objects.count()

    for date in (days_ago(4), days_ago(400), days_ago(-1)):
        body = entry(rows, date=date, note="a note does not help", **fields)
        assert list(post(client, url, body, expect=400).json()) == ["date"]
    assert StockMovement.objects.count() == before

    # Nobody records an older entry (user decision 2026-12-18), so the message sends nobody to
    # the Admin.
    body = entry(rows, date=days_ago(4), **fields)
    [message] = post(client, url, body, expect=400).json()["date"]
    assert message == "The date can be at most 3 days ago. Older entries cannot be recorded."


@pytest.mark.parametrize("kind", KINDS)
def test_ac11_the_admin_cannot_make_an_entry_of_any_date(admin, entries, kind):
    url, rows, _, fields = entries[kind]
    before = StockMovement.objects.count()

    for date in (days_ago(0), days_ago(4), days_ago(400)):
        body = entry(rows, date=date, note="found an old bill", **fields)
        post(admin, url, body, expect=403)
    assert StockMovement.objects.count() == before


@pytest.mark.parametrize("date", ["", None, "16/12/2026", "2026-02-30", "today"])
def test_ac11_a_wrong_date_is_refused(store, vendor, rice, date):
    body = entry({rice: 1}, vendor=vendor.pk, date=date)

    assert list(post(store, RECEIPTS, body, expect=400).json()) == ["date"]


def test_ac11_today_is_the_date_in_kolkata(monkeypatch):
    # 19:00 UTC on 1 March is 00:30 on 2 March in Kolkata.
    moment = datetime(2027, 3, 1, 19, 0, tzinfo=UTC)
    monkeypatch.setattr("django.utils.timezone.now", lambda: moment)

    assert services.today().isoformat() == "2027-03-02"


def test_ac11_a_backdated_entry_is_checked_against_the_current_stock(
    receive, store, send, mess_a, rice
):
    receive({rice: 10}, date=days_ago(3))
    send(mess_a, {rice: 8})

    # 10 kg were there 2 days ago, but only 2 kg are there now.
    body = entry({rice: 5}, mess=mess_a.pk, date=days_ago(2))
    post(store, ISSUES, body, expect=400)


# --- Corrections ---


@pytest.fixture
def old_receipt(admin_user, vendor, rice):
    """A receipt of 4 days ago. No API entry can make one now, but older data (rows from before
    this rule, the demo seed) has them, so it is made through the service."""
    data = {
        "request_id": uuid4(),
        "date": services.today() - timedelta(days=4),
        "vendor": vendor,
        "invoice_no": "",
        "note": "late bill",
        "rows": [{"item": rice, "quantity": Decimal("10")}],
    }
    movements, _ = services.receipt(admin_user, data)
    return f"{MOVEMENTS}{movements[0].pk}/correct/"


def test_ac11_only_the_admin_corrects_an_old_row_and_the_note_is_required(
    old_receipt, store, admin, store_stock
):
    body = correction(replacement={"quantity": "12"}, note="please")
    [message] = post(store, old_receipt, body, expect=400).json()["date"]
    assert message == "The date can be at most 3 days ago. Ask the Admin to correct it."
    # Moving the new row to today does not avoid the rule.
    body = correction(replacement={"date": days_ago(0)}, note="please")
    assert list(post(store, old_receipt, body, expect=400).json()) == ["date"]

    body = correction(replacement={"quantity": "12"})
    assert list(post(admin, old_receipt, body, expect=400).json()) == ["note"]
    assert store_stock() == {"Rice": 10}

    body = correction(replacement={"quantity": "12"}, note="bill checked")
    reversal, new = post(admin, old_receipt, body, expect=201).json()["movements"]
    assert reversal["date"] == new["date"] == days_ago(4)
    assert store_stock() == {"Rice": 12}


def test_ac11_a_row_of_3_days_ago_can_still_be_corrected(receive, store, rice, store_stock):
    [row] = receive({rice: 10}, date=days_ago(3))

    post(store, f"{MOVEMENTS}{row['id']}/correct/", correction(), expect=201)

    assert store_stock() == {}


def test_ac11_a_correction_cannot_move_a_row_to_a_refused_date(receive, store, admin, rice):
    [row] = receive({rice: 10})
    url = f"{MOVEMENTS}{row['id']}/correct/"

    for date in (days_ago(4), days_ago(-1)):
        body = correction(replacement={"date": date}, note="x")
        assert "date" in post(store, url, body, expect=400).json()
    assert "date" in post(admin, url, correction(replacement={"date": days_ago(-1)})).json()
    assert "note" in post(admin, url, correction(replacement={"date": days_ago(4)})).json()
