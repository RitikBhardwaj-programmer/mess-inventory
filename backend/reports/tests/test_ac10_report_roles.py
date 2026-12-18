"""Acceptance tests for report role access (AC10).

The dashboard is the Admin's. Each manager gets the reports of their own data, the same rows as
on their History page (user decision 2026-12-18).
"""

from decimal import Decimal

import pytest

from stock.tests.helpers import STOCK, days_ago, post, save

pytestmark = pytest.mark.django_db

DASHBOARD = "/api/reports/dashboard/"
ISSUES = "/api/reports/issues/"
CONSUMPTION = "/api/reports/consumption/"
ISSUED_VS_CONSUMED = "/api/reports/issued-vs-consumed/"
ITEM_LEDGER = "/api/reports/item-ledger/"
LOSSES = "/api/reports/losses/"


def _dates():
    return {"date_from": days_ago(1), "date_to": days_ago(0)}


def _requests(rice, mess_a):
    """(name, url, params) of a valid request for each report, without a location rule."""
    return [
        ("dashboard", DASHBOARD, {}),
        ("issues", ISSUES, _dates()),
        ("consumption", CONSUMPTION, _dates()),
        ("issued-vs-consumed", ISSUED_VS_CONSUMED, _dates()),
        ("store ledger", ITEM_LEDGER, {**_dates(), "item": rice.pk, "location": "store"}),
        ("mess ledger", ITEM_LEDGER, {**_dates(), "item": rice.pk, "location": mess_a.pk}),
        ("losses", LOSSES, _dates()),
        ("store losses", LOSSES, {**_dates(), "location": "store"}),
        ("mess losses", LOSSES, {**_dates(), "location": mess_a.pk}),
    ]


# Answer per (Admin, Store Manager, Mess Manager of Mess A).
EXPECTED = {
    "dashboard": (200, 403, 403),
    "issues": (200, 200, 200),
    "consumption": (200, 403, 200),
    "issued-vs-consumed": (200, 403, 200),
    "store ledger": (200, 200, 403),
    "mess ledger": (200, 403, 200),
    "losses": (200, 200, 200),
    "store losses": (200, 200, 403),
    "mess losses": (200, 403, 200),
}


def test_ac10_report_role_matrix_with_exports(api, admin, store, mess, rice, mess_a):
    clients = (admin, store, mess)
    for name, url, params in _requests(rice, mess_a):
        assert api.get(url, params).status_code == 401, name
        for client, code in zip(clients, EXPECTED[name], strict=True):
            assert client.get(url, params).status_code == code, (name, code)
            if url == DASHBOARD:
                continue
            for fmt in ("csv", "xlsx", "pdf"):
                response = client.get(url, {**params, "export": fmt})
                assert response.status_code == code, (name, fmt, code)


def test_ac10_the_mess_manager_sees_only_their_own_mess(
    stock_mess, receive, send, mess, other_mess, mess_a, mess_b, rice
):
    stock_mess({rice: 10})
    receive({rice: 4})
    send(mess_b, {rice: 4})
    save(mess, "/api/stock/consumption/", {rice: 3})

    # No filter: the own mess only, never Mess B.
    rows = mess.get(ISSUES, _dates()).json()["sections"][0]["rows"]
    assert [Decimal(row["total"]) for row in rows] == [Decimal("10")]
    columns = [c["label"] for c in mess.get(ISSUES, _dates()).json()["sections"][0]["columns"]]
    assert "Mess B" not in columns

    for url in (ISSUES, CONSUMPTION, ISSUED_VS_CONSUMED):
        assert mess.get(url, {**_dates(), "mess": mess_b.pk}).status_code == 404
        assert mess.get(url, {**_dates(), "mess": mess_a.pk}).status_code == 200
    ledger = {**_dates(), "item": rice.pk, "location": mess_b.pk}
    assert mess.get(ITEM_LEDGER, ledger).status_code == 404
    assert mess.get(LOSSES, {**_dates(), "location": mess_b.pk}).status_code == 404
    assert other_mess.get(ISSUES, {**_dates(), "mess": mess_a.pk}).status_code == 404


def test_ac10_the_answer_does_not_tell_which_mess_ids_exist(mess, mess_b):
    """Another mess and a mess id that does not exist give the same 404, not 404 against 400."""
    missing = mess_b.pk + 1000
    for params in ({"mess": mess_b.pk}, {"mess": missing}, {"mess": "x"}):
        assert mess.get(ISSUES, {**_dates(), **params}).status_code == 404, params
    for location in (mess_b.pk, missing):
        assert mess.get(LOSSES, {**_dates(), "location": location}).status_code == 404


def test_ac10_losses_without_a_location_show_only_the_own_location(
    stock_mess, receive, store, mess, rice
):
    stock_mess({rice: 10})
    receive({rice: 10})
    save(store, "/api/stock/wastage/", [{"item": rice.pk, "quantity": "1", "reason": "rats"}])
    save(mess, "/api/stock/wastage/", [{"item": rice.pk, "quantity": "2", "reason": "spoiled"}])

    def locations(client):
        details = client.get(LOSSES, _dates()).json()["sections"][1]
        return {row["location"] for row in details["rows"]}

    assert locations(store) == {"Store"}
    assert locations(mess) == {"Mess A"}


def test_ac10_the_store_manager_sees_issues_to_every_mess(
    stock_mess, receive, send, store, mess_b, rice
):
    stock_mess({rice: 10})
    receive({rice: 6})
    [pending] = send(mess_b, {rice: 4})
    post(store, f"{STOCK}issues/{pending['id']}/cancel/", expect=200)
    send(mess_b, {rice: 2})

    labels = [c["label"] for c in store.get(ISSUES, _dates()).json()["sections"][0]["columns"]]
    assert {"Mess A", "Mess B"} <= set(labels)
