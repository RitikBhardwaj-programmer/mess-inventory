"""Acceptance tests for report exports (AC9): CSV, Excel and PDF."""

import codecs
import csv
import datetime
import io
import re
from decimal import Decimal
from uuid import uuid4

import openpyxl
import pytest

from accounts.tests.helpers import make_mess
from catalog.tests.helpers import make_item
from reports import exporters, queries, views
from stock import services
from stock.tests.helpers import (
    CONSUMPTION,
    ISSUES,
    RECEIPTS,
    STOCK,
    WASTAGE,
    days_ago,
    post,
    save,
)

pytestmark = pytest.mark.django_db

REPORTS = "/api/reports/"


def _seed_all_reports(admin, store, mess, vendor, mess_a, rice, dal):
    save(store, RECEIPTS, {rice: 100, dal: 50}, vendor=vendor.pk)
    [iss] = save(store, ISSUES, {rice: 25}, mess=mess_a.pk, date=days_ago(1))
    post(mess, f"{STOCK}issues/{iss['id']}/accept/", expect=200)
    save(mess, CONSUMPTION, {rice: "12.500"}, date=days_ago(0))
    save(
        mess,
        WASTAGE,
        [{"item": rice.pk, "quantity": "1.250", "reason": "Spilled"}],
        date=days_ago(0),
    )
    [disp] = save(store, ISSUES, {dal: 10}, mess=mess_a.pk, date=days_ago(1))
    post(mess, f"{STOCK}issues/{disp['id']}/dispute/", {"note": "short"}, expect=200)
    post(
        admin,
        f"{STOCK}issues/{disp['id']}/resolve-loss/",
        {"request_id": str(uuid4()), "received_quantity": "8", "note": "2 lost"},
        expect=201,
    )


def _table_rows_from_csv(content: bytes, section_count: int):
    assert content.startswith(codecs.BOM_UTF8)
    text = content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    # Header block ends at the first blank row.
    blank_indices = [i for i, r in enumerate(rows) if r == []]
    assert len(blank_indices) >= section_count
    sections = []
    pos = blank_indices[0] + 1
    for end in blank_indices[1 : 1 + section_count]:
        block = rows[pos:end]
        # First row in block is section title, second is column headers, rest are data rows.
        sections.append(block[2:])
        pos = end + 1
    return text, sections


def test_ac9_all_reports_export_to_csv_xlsx_and_pdf_with_same_numbers(
    admin, admin_user, store, mess, vendor, mess_a, rice, dal, monkeypatch
):
    _seed_all_reports(admin, store, mess, vendor, mess_a, rice, dal)
    d_from, d_to = days_ago(2), days_ago(0)

    captured_reports = []
    real_to_pdf = exporters.to_pdf

    def spy_to_pdf(report, user):
        captured_reports.append((report, user))
        return real_to_pdf(report, user)

    monkeypatch.setitem(views.EXPORT_HANDLERS, "pdf", ("application/pdf", spy_to_pdf))

    endpoints = [
        ("issues", f"{REPORTS}issues/", {"date_from": d_from, "date_to": d_to}, "issue-report"),
        (
            "consumption",
            f"{REPORTS}consumption/",
            {"date_from": d_from, "date_to": d_to},
            "consumption-report",
        ),
        (
            "issued-vs-consumed",
            f"{REPORTS}issued-vs-consumed/",
            {"date_from": d_from, "date_to": d_to},
            "issued-vs-consumed",
        ),
        (
            "item-ledger",
            f"{REPORTS}item-ledger/",
            {"date_from": d_from, "date_to": d_to, "item": rice.pk, "location": "store"},
            "item-ledger",
        ),
        ("losses", f"{REPORTS}losses/", {"date_from": d_from, "date_to": d_to}, "losses-report"),
    ]

    for name, url, params, slug in endpoints:
        json_data = admin.get(url, params).json()
        sections = json_data["sections"]

        # CSV
        csv_resp = admin.get(url, {**params, "export": "csv"})
        assert csv_resp.status_code == 200, name
        assert csv_resp["Content-Type"].startswith("text/csv")
        assert csv_resp["Cache-Control"] == "no-store"
        assert f'filename="{slug}_{d_from}_{d_to}.csv"' in csv_resp["Content-Disposition"]

        csv_text, csv_sections = _table_rows_from_csv(csv_resp.content, len(sections))
        assert admin_user.email not in csv_text
        assert "Exported by" in csv_text
        for sec, csv_rows in zip(sections, csv_sections, strict=True):
            assert len(csv_rows) == len(sec["rows"])
            for json_row, csv_row in zip(sec["rows"], csv_rows, strict=True):
                for col_idx, col in enumerate(sec["columns"]):
                    if col["kind"] == "quantity":
                        val = json_row[col["key"]]
                        if val is None:
                            assert csv_row[col_idx] == ""
                        else:
                            assert Decimal(csv_row[col_idx]) == Decimal(val)
                            assert not csv_row[col_idx].endswith(".000")

        # Excel
        xlsx_resp = admin.get(url, {**params, "export": "xlsx"})
        assert xlsx_resp.status_code == 200, name
        assert "spreadsheetml.sheet" in xlsx_resp["Content-Type"]
        assert f'filename="{slug}_{d_from}_{d_to}.xlsx"' in xlsx_resp["Content-Disposition"]
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_resp.content))
        assert len(wb.sheetnames) == len(sections)

        for sheet_name, sec in zip(wb.sheetnames, sections, strict=True):
            ws = wb[sheet_name]
            header_label = sec["columns"][0]["label"]
            header_row = next(
                r_idx
                for r_idx in range(1, ws.max_row + 1)
                if ws.cell(row=r_idx, column=1).value == header_label
            )
            assert ws.cell(row=header_row, column=1).font.bold is True
            assert ws.freeze_panes == f"A{header_row + 1}"
            for row_offset, json_row in enumerate(sec["rows"], start=1):
                r_idx = header_row + row_offset
                for col_idx, col in enumerate(sec["columns"], start=1):
                    cell = ws.cell(row=r_idx, column=col_idx)
                    val = json_row[col["key"]]
                    if col["kind"] == "quantity":
                        if val is None:
                            assert cell.value is None
                        else:
                            assert isinstance(cell.value, (int, float, Decimal))
                            assert Decimal(str(cell.value)) == Decimal(val)
                    elif col["kind"] == "date" and val is not None:
                        assert isinstance(cell.value, (datetime.date, datetime.datetime))

        # PDF
        pdf_resp = admin.get(url, {**params, "export": "pdf"})
        assert pdf_resp.status_code == 200, name
        assert pdf_resp["Content-Type"] == "application/pdf"
        assert f'filename="{slug}_{d_from}_{d_to}.pdf"' in pdf_resp["Content-Disposition"]
        assert pdf_resp.content.startswith(b"%PDF")

        report_obj, export_user = captured_reports[-1]
        _, _, _, pdf_tables, pdf_raw_rows = exporters.build_pdf_story(report_obj, export_user)
        assert len(pdf_tables) == len(sections)
        for sec, table, raw_rows in zip(sections, pdf_tables, pdf_raw_rows, strict=True):
            assert table.repeatRows == 1
            assert len(raw_rows) == len(sec["rows"]) + 1
            for json_row, pdf_row in zip(sec["rows"], raw_rows[1:], strict=True):
                for col_idx, col in enumerate(sec["columns"]):
                    if col["kind"] == "quantity":
                        val = json_row[col["key"]]
                        if val is None:
                            assert pdf_row[col_idx] == ""
                        else:
                            assert Decimal(pdf_row[col_idx]) == Decimal(val)
                            assert not pdf_row[col_idx].endswith(".000")

    # Verify LongTable repeatRows == 1 and row values for a 3+ page PDF.
    many_messes = [make_mess(f"Demo Extra Mess {i:02d}") for i in range(1, 5)]
    many_items = [make_item(f"Multi Page Item {i:02d}") for i in range(1, 75)]
    save(store, RECEIPTS, {item: 100 for item in many_items}, vendor=vendor.pk)
    for m in many_messes:
        save(store, ISSUES, {item: 2 for item in many_items}, mess=m.pk)

    big_report = queries.issue_report(
        date_from=datetime.date.fromisoformat(d_from), date_to=datetime.date.fromisoformat(d_to)
    )
    _, _, _, tables, raw_rows = exporters.build_pdf_story(big_report, admin_user)
    assert len(tables) == 1
    assert tables[0].repeatRows == 1
    assert len(raw_rows[0]) == len(big_report.sections[0].rows) + 1

    big_pdf = exporters.to_pdf(big_report, admin_user)
    assert big_pdf.startswith(b"%PDF")
    page_count = len(re.findall(rb"/Type\s*/Page\b", big_pdf))
    assert page_count >= 3
    assert services.balance(many_items[0], services.STORE) == Decimal("92")
