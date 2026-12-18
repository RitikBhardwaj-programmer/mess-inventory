"""Tests for the Admin dashboard, odd/invalid inputs, special characters and query counts."""

import io
from datetime import timedelta
from decimal import Decimal

import openpyxl
import pytest

from accounts.tests.helpers import make_mess
from catalog.tests.helpers import make_item
from stock import services
from stock.tests.helpers import (
    CONSUMPTION,
    ISSUES,
    MOVEMENTS,
    RECEIPTS,
    RETURNS,
    STOCK,
    correction,
    days_ago,
    post,
    save,
    through_service,
)

pytestmark = pytest.mark.django_db

DASHBOARD = "/api/reports/dashboard/"
ISSUES_REPORT = "/api/reports/issues/"
CONSUMPTION_REPORT = "/api/reports/consumption/"
ITEM_LEDGER_REPORT = "/api/reports/item-ledger/"
LOSSES_REPORT = "/api/reports/losses/"


def test_dashboard_stock_queues_and_missing_consumption_yesterday(
    admin, store, mess, other_mess, vendor, mess_a, mess_b, rice, dal, eggs
):
    rice.reorder_level = Decimal("20.000")
    rice.save()
    dal.reorder_level = Decimal("0.000")
    dal.save()
    eggs.is_active = False
    eggs.reorder_level = Decimal("10.000")
    eggs.save()

    # Rice at store ends at 20 (is_low=True); Dal is 0 <= 0 (is_low=True); inactive Eggs omitted.
    save(store, RECEIPTS, {rice: 30}, vendor=vendor.pk)
    [iss_a] = save(store, ISSUES, {rice: 10}, mess=mess_a.pk, date=days_ago(1))
    post(mess, f"{STOCK}issues/{iss_a['id']}/accept/", expect=200)

    # Pending issue, disputed issue, pending return, disputed return.
    [pend_iss] = save(store, ISSUES, {rice: 5}, mess=mess_b.pk, date=days_ago(0))
    # Re-receive so rice is back at 20.
    save(store, RECEIPTS, {rice: 5}, vendor=vendor.pk)
    [disp_iss] = save(store, ISSUES, {rice: 2}, mess=mess_b.pk, date=days_ago(0))
    post(other_mess, f"{STOCK}issues/{disp_iss['id']}/dispute/", {"note": "bad"}, expect=200)
    save(store, RECEIPTS, {rice: 2}, vendor=vendor.pk)

    [pend_ret] = save(mess, RETURNS, {rice: 1}, date=days_ago(0))
    [disp_ret] = save(mess, RETURNS, {rice: 1}, date=days_ago(0))
    post(store, f"{STOCK}returns/{disp_ret['id']}/dispute/", {"note": "damp"}, expect=200)

    # Mess A records consumption yesterday, then reverses it -> counts as missing!
    [cons_a] = save(mess, CONSUMPTION, {rice: 2}, date=days_ago(1))
    post(mess, f"{MOVEMENTS}{cons_a['id']}/correct/", correction(replacement=None), expect=201)

    # Inactive mess must not appear in missing consumption yesterday.
    inactive_mess = make_mess("Mess Inactive")
    inactive_mess.is_active = False
    inactive_mess.save()

    resp = admin.get(DASHBOARD)
    assert resp.status_code == 200
    data = resp.json()

    stock_by_name = {r["item_name"]: r for r in data["store_stock"]}
    assert set(stock_by_name) == {"Dal", "Rice"}
    assert Decimal(stock_by_name["Rice"]["balance"]) == Decimal("20")
    assert stock_by_name["Rice"]["is_low"] is True
    assert stock_by_name["Dal"]["is_low"] is True
    assert data["low_stock_count"] == 2

    assert data["pending_issues"]["count"] == 1
    assert data["pending_issues"]["oldest"][0]["id"] == pend_iss["id"]
    assert data["disputed"]["count"] == 2
    assert {r["id"] for r in data["disputed"]["oldest"]} == {disp_iss["id"], disp_ret["id"]}
    assert data["pending_returns"]["count"] == 1
    assert data["pending_returns"]["oldest"][0]["id"] == pend_ret["id"]

    missing_names = [m["name"] for m in data["messes_without_consumption_yesterday"]]
    assert missing_names == ["Mess A", "Mess B"]


def test_dashboard_limits_oldest_to_ten_in_date_order(
    admin_user, admin, store, vendor, mess_a, rice
):
    through_service(
        admin_user, "receipt", {rice: 100}, vendor=vendor, date=days_ago(5), note="seed"
    )
    created_ids = []
    for offset in range(12):
        # Alternate dates so oldest-by-date comes first.
        d = days_ago(3 if offset >= 6 else 1)
        [row] = save(store, ISSUES, {rice: 1}, mess=mess_a.pk, date=d)
        created_ids.append((d, row["id"]))

    data = admin.get(DASHBOARD).json()
    assert data["pending_issues"]["count"] == 12
    assert len(data["pending_issues"]["oldest"]) == 10
    expected_ids = [pk for _, pk in sorted(created_ids)[:10]]
    assert [r["id"] for r in data["pending_issues"]["oldest"]] == expected_ids


def test_invalid_inputs_return_400_never_500(admin, rice):
    admin.raise_request_exception = False
    today = services.today()
    too_long_start = (today - timedelta(days=367)).isoformat()
    thirty_digits = "1" + "0" * 29

    bad_cases = [
        (ISSUES_REPORT, {}),
        (ISSUES_REPORT, {"date_from": today.isoformat()}),
        (ISSUES_REPORT, {"date_from": today.isoformat(), "date_to": days_ago(2)}),
        (ISSUES_REPORT, {"date_from": too_long_start, "date_to": today.isoformat()}),
        (ISSUES_REPORT, {"date_from": days_ago(1), "date_to": today.isoformat(), "item": "abc"}),
        (
            ISSUES_REPORT,
            {"date_from": days_ago(1), "date_to": today.isoformat(), "item": thirty_digits},
        ),
        (
            ISSUES_REPORT,
            {"date_from": days_ago(1), "date_to": today.isoformat(), "mess": thirty_digits},
        ),
        (
            ISSUES_REPORT,
            {"date_from": days_ago(1), "date_to": today.isoformat(), "category": thirty_digits},
        ),
        (
            ISSUES_REPORT,
            {"date_from": days_ago(1), "date_to": today.isoformat(), "export": "exe"},
        ),
        (ITEM_LEDGER_REPORT, {"date_from": days_ago(1), "date_to": today.isoformat()}),
        (
            ITEM_LEDGER_REPORT,
            {
                "date_from": days_ago(1),
                "date_to": today.isoformat(),
                "item": rice.pk,
                "location": "abc",
            },
        ),
        (
            ITEM_LEDGER_REPORT,
            {
                "date_from": days_ago(1),
                "date_to": today.isoformat(),
                "item": rice.pk,
                "location": thirty_digits,
            },
        ),
        (
            LOSSES_REPORT,
            {"date_from": days_ago(1), "date_to": today.isoformat(), "location": "abc"},
        ),
    ]

    for url, params in bad_cases:
        resp = admin.get(url, params)
        assert resp.status_code == 400, (url, params, resp.content)


def test_special_characters_hindi_and_formula_injection_in_all_exports(
    admin, store, vendor, mess_a
):
    formula_item = make_item("=1+1")
    xml_item = make_item("<b")
    hindi_item = make_item("चावल Rice\x07")
    save(store, RECEIPTS, {formula_item: 10, xml_item: 10, hindi_item: 10}, vendor=vendor.pk)
    save(store, ISSUES, {formula_item: 2, xml_item: 3, hindi_item: 4}, mess=mess_a.pk)

    params = {"date_from": days_ago(1), "date_to": days_ago(0)}

    csv_text = admin.get(ISSUES_REPORT, {**params, "export": "csv"}).content.decode("utf-8-sig")
    assert "'=1+1" in csv_text
    assert "चावल Rice" in csv_text

    xlsx_bytes = admin.get(ISSUES_REPORT, {**params, "export": "xlsx"}).content
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    ws = wb.active
    formula_cell = next(
        ws.cell(row=r, column=1)
        for r in range(1, ws.max_row + 1)
        if ws.cell(row=r, column=1).value == "=1+1"
    )
    assert formula_cell.data_type == "s"

    pdf_bytes = admin.get(ISSUES_REPORT, {**params, "export": "pdf"}).content
    assert pdf_bytes.startswith(b"%PDF")


def test_negative_quantity_is_not_formula_escaped_in_csv_or_text_in_xlsx(
    admin_user, admin, store, mess, vendor, mess_a, rice
):
    through_service(admin_user, "receipt", {rice: 20}, vendor=vendor, date=days_ago(5), note="seed")
    [old_iss] = through_service(
        admin_user, "issue", {rice: 10}, mess=mess_a, date=days_ago(5), note="old"
    )
    post(mess, f"{STOCK}issues/{old_iss['id']}/accept/", expect=200)
    save(mess, CONSUMPTION, {rice: 4}, date=days_ago(1))

    import csv

    params = {"date_from": days_ago(2), "date_to": days_ago(0)}
    csv_text = admin.get(
        f"{REPORTS_BASE}issued-vs-consumed/", {**params, "export": "csv"}
    ).content.decode("utf-8-sig")
    csv_rows = list(csv.reader(io.StringIO(csv_text)))
    data_row = next(r for r in csv_rows if r and r[0] == "Mess A")
    assert data_row[-1] == "-4"

    xlsx_bytes = admin.get(
        f"{REPORTS_BASE}issued-vs-consumed/", {**params, "export": "xlsx"}
    ).content
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    ws = wb.active
    xlsx_row = next(
        r for r in range(1, ws.max_row + 1) if ws.cell(row=r, column=1).value == "Mess A"
    )
    diff_cell = ws.cell(row=xlsx_row, column=8)
    assert Decimal(str(diff_cell.value)) == Decimal("-4")


def test_query_counts_stay_bounded_with_many_rows(
    admin, store, mess, vendor, mess_a, mess_b, rice, dal, django_assert_max_num_queries
):
    save(store, RECEIPTS, {rice: 500, dal: 500}, vendor=vendor.pk)
    for d_off in range(4):
        d = days_ago(d_off)
        for m_obj, m_client in ((mess_a, mess), (mess_b, None)):
            rows = save(store, ISSUES, {rice: 5, dal: 5}, mess=m_obj.pk, date=d)
            if m_client:
                for row in rows:
                    post(m_client, f"{STOCK}issues/{row['id']}/accept/", expect=200)
        save(mess, CONSUMPTION, {rice: 1, dal: 1}, date=d)

    params = {"date_from": days_ago(3), "date_to": days_ago(0)}
    with django_assert_max_num_queries(14):
        assert admin.get(DASHBOARD).status_code == 200
    with django_assert_max_num_queries(6):
        assert admin.get(ISSUES_REPORT, params).status_code == 200
    with django_assert_max_num_queries(5):
        assert admin.get(CONSUMPTION_REPORT, params).status_code == 200
    with django_assert_max_num_queries(5):
        assert admin.get(f"{REPORTS_BASE}issued-vs-consumed/", params).status_code == 200
    with django_assert_max_num_queries(5):
        assert admin.get(LOSSES_REPORT, params).status_code == 200
    with django_assert_max_num_queries(6):
        assert (
            admin.get(
                ITEM_LEDGER_REPORT, {**params, "item": rice.pk, "location": "store"}
            ).status_code
            == 200
        )


REPORTS_BASE = "/api/reports/"
