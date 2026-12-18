"""AC10: every stock endpoint, with every role and method."""

from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from accounts.models import User
from accounts.tests.helpers import client_for, make_user
from stock.models import StockMovement
from stock.tests.helpers import (
    ADJUSTMENTS,
    CONSUMPTION,
    ISSUES,
    MOVEMENTS,
    RECEIPTS,
    RETURNS,
    STOCK,
    STORE_BALANCE,
    WASTAGE,
    days_ago,
    entry,
    mess_balance_url,
    post,
    save,
)
from stock.urls import urlpatterns

pytestmark = pytest.mark.django_db

ROLES = ["ADMIN", "STORE_MANAGER", "MESS_MANAGER"]

# Route name: the answer to a valid POST for Admin, Store Manager, Mess Manager of that mess.
POST_MATRIX = {
    # The Admin makes no entries; nobody adjusts the stock of a mess.
    "stock-receipt": (403, 201, 403),
    "stock-issue": (403, 201, 403),
    "stock-return": (403, 403, 201),
    "stock-consumption": (403, 403, 201),
    "stock-wastage": (403, 403, 201),  # At a mess. The store: test below.
    "stock-adjustment": (403, 403, 403),  # At a mess. The store: test below.
    "stock-issue-accept": (403, 403, 200),
    "stock-issue-dispute": (403, 403, 200),
    "stock-issue-cancel": (200, 200, 403),
    "stock-issue-resolve-cancel": (200, 403, 403),
    "stock-issue-resolve-confirm": (200, 403, 403),
    "stock-issue-resolve-loss": (201, 403, 403),
    "stock-return-accept": (403, 200, 403),
    "stock-return-dispute": (403, 200, 403),
    "stock-return-cancel": (200, 403, 200),
    "stock-return-resolve-cancel": (200, 403, 403),
    "stock-return-resolve-confirm": (200, 403, 403),
    # On a consumption row. All other rows: test_ac8_who_may_correct_which_row.
    "stock-movement-correct": (201, 404, 201),
}
# The Store Manager reaches these endpoints, but only for the store.
REFUSED_FOR_THE_LOCATION = {
    ("stock-wastage", "STORE_MANAGER"),
    ("stock-adjustment", "STORE_MANAGER"),
}
GET_MATRIX = {
    "stock-movement-list": (200, 200, 200),
    "stock-movement-detail": (200, 200, 200),  # An issue.
    "stock-store-balance": (200, 200, 403),
    "stock-mess-balance": (200, 403, 200),
}
# Routes with both GET and POST, so outside the one-method tables. Their role tests:
# the bill route in test_receipt_bill.py (`test_who_may_attach_and_download`, `..._other_methods`).
OWN_TESTS = {"stock-movement-bill"}


@pytest.fixture
def clients(admin, store, mess):
    return dict(zip(ROLES, (admin, store, mess), strict=True))


@pytest.fixture
def targets(stock_mess, receive, send, store, mess, vendor, mess_a, rice):
    """A URL and a valid POST body for every route."""
    stock_mess({rice: 40})
    receive({rice: 50})
    note = {"note": "checked"}

    def issue(disputed=False):
        [row] = send(mess_a, {rice: 2})
        if disputed:
            post(mess, f"{ISSUES}{row['id']}/dispute/", note, expect=200)
        return f"{ISSUES}{row['id']}/"

    def returned(disputed=False):
        [row] = save(mess, RETURNS, {rice: 2})
        if disputed:
            post(store, f"{RETURNS}{row['id']}/dispute/", note, expect=200)
        return f"{RETURNS}{row['id']}/"

    [eaten] = save(mess, CONSUMPTION, {rice: 1})
    plain = [{"item": rice.pk, "quantity": "1"}]
    reasoned = [{**plain[0], "reason": "count", "direction": "DECREASE"}]
    issue_url = issue()
    return {
        "stock-receipt": (RECEIPTS, entry(plain, vendor=vendor.pk)),
        "stock-issue": (ISSUES, entry(plain, mess=mess_a.pk)),
        "stock-return": (RETURNS, entry(plain, mess=mess_a.pk)),
        "stock-consumption": (
            CONSUMPTION,
            # Another date, because one row per item and date is the limit.
            entry(plain, mess=mess_a.pk, date=days_ago(1)),
        ),
        "stock-wastage": (WASTAGE, entry(reasoned, mess=mess_a.pk)),
        "stock-adjustment": (ADJUSTMENTS, entry(reasoned, mess=mess_a.pk)),
        "stock-issue-accept": (f"{issue()}accept/", {}),
        "stock-issue-dispute": (f"{issue()}dispute/", note),
        "stock-issue-cancel": (f"{issue()}cancel/", {}),
        "stock-issue-resolve-cancel": (f"{issue(True)}resolve-cancel/", note),
        "stock-issue-resolve-confirm": (f"{issue(True)}resolve-confirm/", note),
        "stock-issue-resolve-loss": (
            f"{issue(True)}resolve-loss/",
            {**note, "request_id": str(uuid4()), "received_quantity": "1"},
        ),
        "stock-return-accept": (f"{returned()}accept/", {}),
        "stock-return-dispute": (f"{returned()}dispute/", note),
        "stock-return-cancel": (f"{returned()}cancel/", {}),
        "stock-return-resolve-cancel": (f"{returned(True)}resolve-cancel/", note),
        "stock-return-resolve-confirm": (f"{returned(True)}resolve-confirm/", note),
        "stock-movement-correct": (
            f"{MOVEMENTS}{eaten['id']}/correct/",
            {"request_id": str(uuid4()), "reason": "typing mistake", "replacement": None},
        ),
        "stock-movement-list": (MOVEMENTS, {}),
        "stock-movement-detail": (issue_url.replace(ISSUES, MOVEMENTS), {}),
        "stock-store-balance": (STORE_BALANCE, {}),
        "stock-mess-balance": (mess_balance_url(mess_a), {}),
    }


def send_request(client, method, url, body):
    # A GET has no body: the test client would put it in the query string.
    return getattr(client, method)(url, None if method == "get" else body, format="json")


def test_ac10_the_tables_cover_every_route(targets):
    routes = {pattern.name for pattern in urlpatterns}

    assert routes - OWN_TESTS == set(POST_MATRIX) | set(GET_MATRIX) == set(targets)
    assert OWN_TESTS <= routes


@pytest.mark.parametrize("role", ROLES)
def test_ac10_stock_role_matrix(clients, targets, role):
    client, column = clients[role], ROLES.index(role)
    before = StockMovement.objects.count()

    for table, allowed_method in ((POST_MATRIX, "post"), (GET_MATRIX, "get")):
        for route, codes in table.items():
            url, body = targets[route]
            # A role without access gets 403 for every method, the others 405.
            reaches = codes[column] != 403 or (route, role) in REFUSED_FOR_THE_LOCATION
            closed = 405 if reaches else 403
            for method in {"get", "post", "put", "patch", "delete"} - {allowed_method}:
                response = send_request(client, method, url, body)
                assert response.status_code == closed, (route, method, response.content)
    assert StockMovement.objects.count() == before

    for table, method in ((GET_MATRIX, "get"), (POST_MATRIX, "post")):
        for route, codes in table.items():
            url, body = targets[route]
            response = send_request(client, method, url, body)
            assert response.status_code == codes[column], (route, response.content)


def test_ac10_anonymous_and_temporary_password_reach_nothing(targets, mess_b):
    temporary = make_user(
        "temp", role=User.Role.MESS_MANAGER, mess=mess_b, must_change_password=True
    )
    for client, code in ((APIClient(), 401), (client_for(temporary), 403)):
        for url, body in targets.values():
            for method in ("get", "post", "put", "patch", "delete"):
                response = send_request(client, method, url, body)
                assert response.status_code == code, (method, url)


@pytest.mark.parametrize("url", [WASTAGE, ADJUSTMENTS])
def test_ac10_only_the_store_manager_changes_the_store_stock(
    receive, admin, store, mess, rice, url, store_stock
):
    receive({rice: 10})
    rows = [{"item": rice.pk, "quantity": "1", "reason": "count", "direction": "DECREASE"}]

    post(mess, url, entry(rows, mess=None), expect=403)
    post(admin, url, entry(rows, mess=None), expect=403)
    assert store_stock() == {"Rice": 10}
    save(store, url, rows)
    save(store, url, rows, mess=None)
    assert store_stock() == {"Rice": 8}


def test_ac10_the_api_never_shows_an_email(receive, stock_mess, store, mess, admin, rice):
    stock_mess({rice: 5})

    for client in (store, mess, admin):
        assert b"@" not in client.get(MOVEMENTS).content


def test_ac10_stock_prefix_is_the_documented_one():
    assert all(str(pattern.pattern).startswith("stock/") for pattern in urlpatterns)
    assert STOCK == "/api/stock/"
