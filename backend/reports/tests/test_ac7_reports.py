"""Acceptance tests for report numbers (AC7) and report-specific rules."""

from collections import defaultdict
from decimal import Decimal
from uuid import uuid4

import pytest

from accounts.tests.helpers import make_mess
from catalog.tests.helpers import ensure_category, make_item
from stock import services
from stock.models import StockMovement
from stock.tests.helpers import (
    ADJUSTMENTS,
    CONSUMPTION,
    ISSUES,
    MOVEMENTS,
    RECEIPTS,
    RETURNS,
    STOCK,
    WASTAGE,
    correction,
    days_ago,
    post,
    save,
    through_service,
)

pytestmark = pytest.mark.django_db

REPORTS = "/api/reports/"
ISSUES_REPORT = f"{REPORTS}issues/"
CONSUMPTION_REPORT = f"{REPORTS}consumption/"
ISSUED_VS_CONSUMED_REPORT = f"{REPORTS}issued-vs-consumed/"
ITEM_LEDGER_REPORT = f"{REPORTS}item-ledger/"
LOSSES_REPORT = f"{REPORTS}losses/"


def _section_by_title(data, index=0):
    return data["sections"][index]


def test_ac7_issue_report_matches_ledger_per_mess_and_item(
    admin_user, admin, store, mess, other_mess, vendor, mess_a, mess_b, rice, dal
):
    date_from = days_ago(3)
    date_to = days_ago(1)

    # Stock up store on an older date (Admin with note).
    through_service(
        admin_user, "receipt", {rice: 200, dal: 200}, vendor=vendor, date=days_ago(5), note="seed"
    )

    # Outside range (before date_from, and today after date_to): excluded from totals.
    through_service(
        admin_user, "issue", {rice: 5}, mess=mess_a, date=days_ago(4), note="before range"
    )
    save(store, ISSUES, {rice: 7}, mess=mess_b.pk, date=days_ago(0))

    # Edge dates: pending and accepted issues inside [date_from, date_to].
    [pending_a] = save(store, ISSUES, {rice: 12}, mess=mess_a.pk, date=date_from)
    [accepted_a] = save(store, ISSUES, {rice: 8}, mess=mess_a.pk, date=date_to)
    post(mess, f"{STOCK}issues/{accepted_a['id']}/accept/", expect=200)

    [accepted_b, dal_b] = save(store, ISSUES, {rice: 15, dal: 20}, mess=mess_b.pk, date=days_ago(2))
    post(other_mess, f"{STOCK}issues/{accepted_b['id']}/accept/", expect=200)
    post(other_mess, f"{STOCK}issues/{dal_b['id']}/accept/", expect=200)

    # Cancelled issue: excluded.
    [cancelled] = save(store, ISSUES, {rice: 9}, mess=mess_a.pk, date=days_ago(2))
    post(store, f"{STOCK}issues/{cancelled['id']}/cancel/", expect=200)

    # Disputed issue: excluded from quantities, counted in note.
    [disputed_row] = save(store, ISSUES, {rice: 11}, mess=mess_a.pk, date=days_ago(2))
    post(mess, f"{STOCK}issues/{disputed_row['id']}/dispute/", {"note": "short"}, expect=200)

    # Corrected (reversed + replacement) accepted issue.
    [to_correct] = save(store, ISSUES, {dal: 10}, mess=mess_a.pk, date=days_ago(2))
    post(mess, f"{STOCK}issues/{to_correct['id']}/accept/", expect=200)
    post(
        admin,
        f"{MOVEMENTS}{to_correct['id']}/correct/",
        correction(replacement={"quantity": "6.500"}),
        expect=201,
    )

    response = admin.get(ISSUES_REPORT, {"date_from": date_from, "date_to": date_to})
    assert response.status_code == 200, response.content
    data = response.json()

    assert data["notes"] == ["Disputed issues are not included: 1"]
    section = _section_by_title(data)
    col_by_label = {col["label"]: col["key"] for col in section["columns"]}
    assert list(col_by_label) == ["Item", "Unit", "Mess A", "Mess B", "Total"]

    # Compute expected totals directly from StockMovement in Python.
    expected = defaultdict(lambda: defaultdict(Decimal))
    ledger_rows = StockMovement.objects.filter(
        type=StockMovement.Type.ISSUE,
        status__in=[StockMovement.Status.PENDING, StockMovement.Status.ACCEPTED],
        reversal__isnull=True,
        date__range=(date_from, date_to),
    ).select_related("item", "mess")
    for row in ledger_rows:
        expected[row.item.name][row.mess.name] += row.quantity

    rows_by_item = {row["item_name"]: row for row in section["rows"]}
    assert set(rows_by_item) == {"Dal", "Rice"}
    for item_name, row in rows_by_item.items():
        expected_a = expected[item_name]["Mess A"]
        expected_b = expected[item_name]["Mess B"]
        assert Decimal(row[col_by_label["Mess A"]]) == expected_a
        assert Decimal(row[col_by_label["Mess B"]]) == expected_b
        assert Decimal(row[col_by_label["Total"]]) == expected_a + expected_b

    assert pending_a  # keeps lint clean on unpacked helper


def test_issues_and_consumption_filters_and_inactive_items(
    admin, store, mess, vendor, mess_a, mess_b, rice, dal
):
    pulses = make_item("Chana", category=ensure_category("Pulses"))
    save(store, RECEIPTS, {rice: 50, dal: 50, pulses: 50}, vendor=vendor.pk)
    for m_client, m_obj in ((mess, mess_a),):
        for row in save(store, ISSUES, {rice: 20, pulses: 10}, mess=m_obj.pk):
            post(m_client, f"{STOCK}issues/{row['id']}/accept/", expect=200)
    save(mess, CONSUMPTION, {rice: 4, pulses: 2}, date=days_ago(1))

    # Deactivate item and mess; both must stay in historical reports.
    pulses.is_active = False
    pulses.save()
    inactive_mess = make_mess("Mess C")
    [row_c] = save(store, ISSUES, {dal: 5}, mess=inactive_mess.pk)
    inactive_mess.is_active = False
    inactive_mess.save()

    # Filter by mess_b (which has no issues): still shows only Mess B column, 0 rows.
    resp_b = admin.get(
        ISSUES_REPORT, {"date_from": days_ago(2), "date_to": days_ago(0), "mess": mess_b.pk}
    )
    assert resp_b.status_code == 200
    sec_b = resp_b.json()["sections"][0]
    assert [c["label"] for c in sec_b["columns"]] == ["Item", "Unit", "Mess B", "Total"]
    assert sec_b["rows"] == []

    # Filter by category (Pulses) on consumption: only inactive Chana appears.
    resp_c = admin.get(
        CONSUMPTION_REPORT,
        {"date_from": days_ago(2), "date_to": days_ago(0), "category": pulses.category_id},
    )
    assert resp_c.status_code == 200
    assert [r["item_name"] for r in resp_c.json()["sections"][0]["rows"]] == ["Chana"]
    assert row_c


def test_issued_vs_consumed_excludes_store_wastage_and_adjustments(
    admin_user, admin, store, mess, vendor, mess_a, rice
):
    through_service(
        admin_user, "receipt", {rice: 100}, vendor=vendor, date=days_ago(5), note="seed"
    )
    [old_issue] = through_service(
        admin_user, "issue", {rice: 20}, mess=mess_a, date=days_ago(5), note="old"
    )
    post(mess, f"{STOCK}issues/{old_issue['id']}/accept/", expect=200)

    # Inside range: issue 30 (accepted), return 4 (pending counts!), consume 10, mess waste 2.
    [iss] = save(store, ISSUES, {rice: 30}, mess=mess_a.pk, date=days_ago(2))
    post(mess, f"{STOCK}issues/{iss['id']}/accept/", expect=200)
    # Cancelled issue should not count.
    [iss_cancel] = save(store, ISSUES, {rice: 5}, mess=mess_a.pk, date=days_ago(2))
    post(store, f"{STOCK}issues/{iss_cancel['id']}/cancel/", expect=200)

    save(mess, RETURNS, {rice: 4}, date=days_ago(1))
    [ret_cancel] = save(mess, RETURNS, {rice: 3}, date=days_ago(0))
    post(mess, f"{STOCK}returns/{ret_cancel['id']}/cancel/", expect=200)

    save(mess, CONSUMPTION, {rice: 10}, date=days_ago(1))
    save(
        mess,
        WASTAGE,
        [{"item": rice.pk, "quantity": "2", "reason": "spilled"}],
        date=days_ago(1),
    )
    # Store wastage and store adjustment must not enter mess rows.
    save(
        store,
        WASTAGE,
        [{"item": rice.pk, "quantity": "5", "reason": "store rats"}],
        date=days_ago(1),
    )
    save(
        store,
        ADJUSTMENTS,
        [{"item": rice.pk, "quantity": "1", "direction": "DECREASE", "reason": "count"}],
        date=days_ago(1),
    )

    resp = admin.get(ISSUED_VS_CONSUMED_REPORT, {"date_from": days_ago(3), "date_to": days_ago(0)})
    assert resp.status_code == 200
    data = resp.json()
    assert "not the stock" in data["notes"][0]
    [row] = data["sections"][0]["rows"]
    assert row["mess_name"] == "Mess A"
    assert row["item_name"] == "Rice"
    assert Decimal(row["issued"]) == Decimal("30")
    assert Decimal(row["returned"]) == Decimal("4")
    assert Decimal(row["consumed"]) == Decimal("10")
    assert Decimal(row["wasted"]) == Decimal("2")
    assert Decimal(row["difference"]) == Decimal("14")


def test_losses_merges_reason_case_and_whitespace_and_shows_disputed_issue(
    admin, store, mess, other_mess, vendor, mess_a, mess_b, rice, dal
):
    save(store, RECEIPTS, {rice: 100, dal: 50}, vendor=vendor.pk)
    [iss_a] = save(store, ISSUES, {rice: 30}, mess=mess_a.pk, date=days_ago(1))
    post(mess, f"{STOCK}issues/{iss_a['id']}/accept/", expect=200)
    [iss_b] = save(store, ISSUES, {rice: 20}, mess=mess_b.pk, date=days_ago(1))
    post(other_mess, f"{STOCK}issues/{iss_b['id']}/accept/", expect=200)

    save(
        mess,
        WASTAGE,
        [{"item": rice.pk, "quantity": "2.5", "reason": "Rats"}],
        date=days_ago(1),
    )
    save(
        other_mess,
        WASTAGE,
        [{"item": rice.pk, "quantity": "1.5", "reason": "rats "}],
        date=days_ago(0),
    )

    # Resolved loss creates store wastage linked to disputed issue.
    [disp] = save(store, ISSUES, {dal: 12}, mess=mess_a.pk, date=days_ago(1))
    post(mess, f"{STOCK}issues/{disp['id']}/dispute/", {"note": "missing"}, expect=200)
    post(
        admin,
        f"{STOCK}issues/{disp['id']}/resolve-loss/",
        {"request_id": str(uuid4()), "received_quantity": "9", "note": "3 kg lost"},
        expect=201,
    )

    resp = admin.get(LOSSES_REPORT, {"date_from": days_ago(2), "date_to": days_ago(0)})
    assert resp.status_code == 200
    totals, details = resp.json()["sections"]
    assert len(totals["rows"]) == 2
    rats_total = next(r for r in totals["rows"] if r["item_name"] == "Rice")
    assert Decimal(rats_total["quantity"]) == Decimal("4")

    loss_detail = next(r for r in details["rows"] if r["item_name"] == "Dal")
    assert loss_detail["location"] == "Store"
    assert loss_detail["disputed_issue"] == str(disp["id"])
    assert "@" not in loss_detail["recorded_by"]

    # Location=store filters out mess wastage.
    store_only = admin.get(
        LOSSES_REPORT, {"date_from": days_ago(2), "date_to": days_ago(0), "location": "store"}
    ).json()
    assert [r["item_name"] for r in store_only["sections"][1]["rows"]] == ["Dal"]


def test_item_ledger_balances_pending_reversals_loss_and_negative_day(
    admin_user, admin, store, mess, vendor, mess_a, rice
):
    # Before range: receive 50 on day 6 ago, issue 10 (pending) on day 5 ago -> opening store = 40.
    through_service(
        admin_user, "receipt", {rice: 50}, vendor=vendor, date=days_ago(6), note="opening"
    )
    [pend] = through_service(
        admin_user, "issue", {rice: 10}, mess=mess_a, date=days_ago(5), note="pending"
    )

    # Inside range: accept pending issue? No, keep a new pending issue inside range.
    [pend_in] = save(store, ISSUES, {rice: 5}, mess=mess_a.pk, date=days_ago(2))

    # Reversed receipt inside range.
    [rec] = save(store, RECEIPTS, {rice: 20}, vendor=vendor.pk, date=days_ago(1))
    post(store, f"{MOVEMENTS}{rec['id']}/correct/", correction(replacement=None), expect=201)

    # Disputed + resolve-loss inside range.
    [disp] = save(store, ISSUES, {rice: 15}, mess=mess_a.pk, date=days_ago(1))
    post(mess, f"{STOCK}issues/{disp['id']}/dispute/", {"note": "lost 3"}, expect=200)
    post(
        admin,
        f"{STOCK}issues/{disp['id']}/resolve-loss/",
        {"request_id": str(uuid4()), "received_quantity": "12", "note": "3 lost"},
        expect=201,
    )

    store_resp = admin.get(
        ITEM_LEDGER_REPORT,
        {
            "date_from": days_ago(3),
            "date_to": days_ago(0),
            "item": rice.pk,
            "location": "store",
        },
    )
    assert store_resp.status_code == 200
    store_data = store_resp.json()
    assert store_data["has_negative_day"] is False
    store_rows = store_data["sections"][0]["rows"]
    assert store_rows[0]["type"] == "Opening balance"
    assert Decimal(store_rows[0]["balance"]) == Decimal("40")
    assert store_rows[-1]["type"] == "Closing balance"
    assert Decimal(store_rows[-1]["balance"]) == services.balance(rice, services.STORE)
    # Pending issue inside range appears at store.
    assert any(r["entry_number"] == str(pend_in["id"]) for r in store_rows)
    # Reversal of receipt shows vendor as other side.
    rev_row = next(r for r in store_rows if r["type"] == "Reversal")
    assert rev_row["other_side"] == vendor.name

    # Pending issue must NOT appear at mess_a.
    mess_resp = admin.get(
        ITEM_LEDGER_REPORT,
        {
            "date_from": days_ago(3),
            "date_to": days_ago(0),
            "item": rice.pk,
            "location": mess_a.pk,
        },
    ).json()
    mess_rows = mess_resp["sections"][0]["rows"]
    assert not any(r["entry_number"] == str(pend_in["id"]) for r in mess_rows)
    assert not any(r["entry_number"] == str(pend["id"]) for r in mess_rows)
    assert Decimal(mess_rows[-1]["balance"]) == services.balance(rice, mess_a)

    # Back-dated consumption before the accepted issue creates a negative day at mess_a.
    through_service(
        admin_user,
        "consumption",
        {rice: 5},
        mess=mess_a,
        date=days_ago(4),
        note="backdated consume before arrival",
    )
    neg_resp = admin.get(
        ITEM_LEDGER_REPORT,
        {
            "date_from": days_ago(5),
            "date_to": days_ago(0),
            "item": rice.pk,
            "location": mess_a.pk,
        },
    ).json()
    assert neg_resp["has_negative_day"] is True
    assert "below zero on some days" in neg_resp["notes"][0]
    assert Decimal(neg_resp["sections"][0]["rows"][-1]["balance"]) == services.balance(rice, mess_a)
