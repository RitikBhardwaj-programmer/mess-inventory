"""AC6: a Mess Manager cannot read or change another mess's stock data. It answers 404."""

from decimal import Decimal

import pytest

from accounts.models import User
from accounts.tests.helpers import USERS, client_for, make_user
from stock.models import StockMovement
from stock.tests.helpers import (
    CONSUMPTION,
    MOVEMENTS,
    RETURNS,
    STOCK,
    STORE_BALANCE,
    WASTAGE,
    correction,
    entry,
    mess_balance_url,
    post,
    save,
    through_service,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def mess_a_rows(stock_mess, receive, store, send, mess, admin_user, mess_a, rice):
    """One row of every kind at Mess A, and one at the store: {name: id}."""
    [accepted] = stock_mess({rice: 40})
    receive({rice: 50})
    [pending] = send(mess_a, {rice: 5})
    [eaten] = save(mess, CONSUMPTION, {rice: 1})
    [wasted] = save(mess, WASTAGE, [{"item": rice.pk, "quantity": "1", "reason": "spoiled"}])
    [returned] = save(mess, RETURNS, {rice: 1})
    # No API makes a mess adjustment any more, but older rows (from the Admin) exist.
    row = {"item": rice, "quantity": Decimal("1"), "direction": "INCREASE", "reason": "count"}
    [adjusted] = through_service(admin_user, "adjustment", [row], mess=mess_a)
    url = f"{MOVEMENTS}{wasted['id']}/correct/"
    [reversal] = post(mess, url, correction(), expect=201).json()["movements"]
    rows = {
        "accepted issue": accepted,
        "pending issue": pending,
        "consumption": eaten,
        "wastage": wasted,
        "return": returned,
        "adjustment": adjusted,
        "reversal": reversal,
    }
    return {name: row["id"] for name, row in rows.items()}


def test_ac6_lists_show_only_the_own_mess(mess_a_rows, mess, other_mess):
    own = {row["id"] for row in mess.get(MOVEMENTS).json()["results"]}

    assert own == set(mess_a_rows.values())  # And no store row, such as a receipt.
    assert other_mess.get(MOVEMENTS).json()["results"] == []


def test_ac6_filters_do_not_open_another_mess(mess_a_rows, other_mess, mess_a, rice):
    for params in ({"mess": mess_a.pk}, {"mess": 999999}, {"item": rice.pk}, {"type": "ISSUE"}):
        response = other_mess.get(MOVEMENTS, params)
        assert response.status_code == 200
        assert response.json()["results"] == []


def test_ac6_detail_of_another_mess_is_404(mess_a_rows, mess, other_mess):
    for name, pk in mess_a_rows.items():
        assert mess.get(f"{MOVEMENTS}{pk}/").status_code == 200, name
        assert other_mess.get(f"{MOVEMENTS}{pk}/").status_code == 404, name


def test_ac6_store_rows_are_404_for_a_mess(receive, mess, rice):
    [row] = receive({rice: 1})

    assert mess.get(f"{MOVEMENTS}{row['id']}/").status_code == 404
    post(mess, f"{MOVEMENTS}{row['id']}/correct/", correction(), expect=404)


def test_ac6_balance_of_another_mess_is_404(mess_a_rows, mess, other_mess, mess_a, mess_b):
    assert mess.get(mess_balance_url(mess_a)).status_code == 200
    assert other_mess.get(mess_balance_url(mess_a)).status_code == 404
    assert mess.get(mess_balance_url(mess_b)).status_code == 404
    assert mess.get(f"{STOCK}balances/messes/999999/").status_code == 404


def test_ac6_actions_on_another_mess_are_404(mess_a_rows, other_mess, mess_stock):
    before = mess_stock()
    note = {"note": "not mine"}

    for action in ("accept", "dispute"):
        for body in (note, {}):  # 404 comes before any complaint about the body.
            url = f"{STOCK}issues/{mess_a_rows['pending issue']}/{action}/"
            post(other_mess, url, body, expect=404)
    post(other_mess, f"{STOCK}returns/{mess_a_rows['return']}/cancel/", note, expect=404)
    for pk in mess_a_rows.values():
        for body in (correction(), {}):
            post(other_mess, f"{MOVEMENTS}{pk}/correct/", body, expect=404)

    assert mess_stock() == before
    assert StockMovement.objects.get(pk=mess_a_rows["pending issue"]).status == "PENDING"


@pytest.mark.parametrize("url", [RETURNS, CONSUMPTION, WASTAGE])
def test_ac6_entries_for_another_mess_are_404(
    mess_a_rows, other_mess, mess, mess_a, rice, url, mess_stock
):
    before = mess_stock()
    rows = [{"item": rice.pk, "quantity": "1", "reason": "spoiled"}]

    post(other_mess, url, entry(rows, mess=mess_a.pk), expect=404)
    post(other_mess, url, entry(rows, mess=999999), expect=404)

    assert mess_stock() == before


def test_ac6_a_mess_manager_may_name_their_own_mess(stock_mess, mess, mess_a, rice, mess_stock):
    stock_mess({rice: 5})

    save(mess, CONSUMPTION, {rice: 1}, mess=mess_a.pk)

    assert mess_stock() == {"Rice": 4}


def test_ac6_a_request_id_of_another_mess_shows_nothing(stock_mess, mess, other_mess, rice):
    stock_mess({rice: 5})
    body = entry({rice: 1})
    post(mess, CONSUMPTION, body, expect=201)

    assert list(post(other_mess, CONSUMPTION, body, expect=400).json()) == ["request_id"]


def set_user(admin, user, **fields):
    response = admin.patch(f"{USERS}{user.pk}/", fields, format="json")
    assert response.status_code == 200, response.content


@pytest.mark.parametrize("url", [RETURNS, CONSUMPTION, WASTAGE])
def test_ac6_a_repeated_request_shows_nothing_of_a_mess_that_the_user_left(
    stock_mess, admin, mess, mess_manager, mess_b, rice, url
):
    stock_mess({rice: 5})
    body = entry([{"item": rice.pk, "quantity": "1", "reason": "spoiled"}])
    post(mess, url, body, expect=201)
    set_user(admin, mess_manager, mess=mess_b.pk)

    assert list(post(mess, url, body, expect=400).json()) == ["request_id"]


def test_ac6_a_repeated_request_shows_no_store_row_to_a_former_store_manager(
    receive, admin, store, store_manager, mess_a, rice
):
    receive({rice: 5})
    body = entry([{"item": rice.pk, "quantity": "1", "reason": "rats"}])
    post(store, WASTAGE, body, expect=201)
    set_user(admin, store_manager, role="MESS_MANAGER", mess=mess_a.pk)

    assert list(post(store, WASTAGE, body, expect=400).json()) == ["request_id"]


def test_ac6_a_repeated_correction_shows_a_former_admin_no_other_mess(
    stock_mess, admin, mess_a, mess_b, rice
):
    """The corrected issue is at Mess A, where they are now; the new one is at Mess B."""
    [row] = stock_mess({rice: 5})
    second_admin = make_user("admin2")
    client = client_for(second_admin)
    body = correction(replacement={"mess": mess_b.pk})
    url = f"{MOVEMENTS}{row['id']}/correct/"
    post(client, url, body, expect=201)
    set_user(admin, User.objects.get(role="MESS_MANAGER", mess=mess_a), role="ADMIN", mess=None)
    set_user(admin, second_admin, role="MESS_MANAGER", mess=mess_a.pk)

    assert "movements" not in post(client, url, body, expect=403).json()


def test_ac6_a_repeated_request_may_leave_out_or_name_the_own_mess(
    stock_mess, mess, mess_a, rice, mess_stock
):
    stock_mess({rice: 5})
    body = entry({rice: 1})
    first = post(mess, CONSUMPTION, body, expect=201)

    second = post(mess, CONSUMPTION, {**body, "mess": mess_a.pk}, expect=200)

    assert second.json() == first.json()
    assert mess_stock() == {"Rice": 4}


def test_ac6_a_correction_does_not_show_whether_an_id_exists(
    stock_mess, mess, mess_b, vendor, rice
):
    [issue] = stock_mess({rice: 5})
    [eaten] = save(mess, CONSUMPTION, {rice: 1})
    url = f"{MOVEMENTS}{eaten['id']}/correct/"
    [reversal, _] = post(mess, url, correction(replacement={"quantity": "2"})).json()["movements"]

    for row, status in ((eaten, 400), (issue, 403), (reversal, 400)):
        for field, real in (("mess", mess_b.pk), ("vendor", vendor.pk)):
            url = f"{MOVEMENTS}{row['id']}/correct/"
            answers = [
                post(mess, url, correction(replacement={field: pk}), expect=status).json()
                for pk in (real, 999999)
            ]
            assert answers[0] == answers[1], (row["type"], field)


def test_ac6_a_correction_that_moves_an_issue_shows_each_mess_its_own_part(
    stock_mess, admin, mess, other_mess, mess_a, mess_b, rice
):
    [row] = stock_mess({rice: 5})
    body = correction(replacement={"mess": mess_b.pk})
    reversal, new = post(admin, f"{MOVEMENTS}{row['id']}/correct/", body).json()["movements"]

    assert other_mess.get(f"{MOVEMENTS}{new['id']}/").status_code == 200
    assert other_mess.get(f"{MOVEMENTS}{reversal['id']}/").status_code == 404
    assert mess.get(f"{MOVEMENTS}{reversal['id']}/").status_code == 200
    assert mess.get(f"{MOVEMENTS}{new['id']}/").status_code == 404


def test_ac6_the_store_stock_is_403_for_a_mess(mess):
    assert mess.get(STORE_BALANCE).status_code == 403


def test_the_store_manager_sees_rows_that_touch_the_store_only(mess_a_rows, store):
    shown = {row["id"] for row in store.get(MOVEMENTS).json()["results"]}

    assert {mess_a_rows[name] for name in ("accepted issue", "pending issue", "return")} <= shown
    for name in ("consumption", "wastage", "adjustment", "reversal"):
        assert mess_a_rows[name] not in shown
        assert store.get(f"{MOVEMENTS}{mess_a_rows[name]}/").status_code == 404
