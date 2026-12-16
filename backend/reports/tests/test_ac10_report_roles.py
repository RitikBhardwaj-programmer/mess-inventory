"""Acceptance tests for report role access (AC10)."""

import pytest

from stock.tests.helpers import days_ago

pytestmark = pytest.mark.django_db


def _report_requests(rice):
    d = days_ago(0)
    return [
        ("/api/reports/dashboard/", {}),
        ("/api/reports/issues/", {"date_from": d, "date_to": d}),
        ("/api/reports/consumption/", {"date_from": d, "date_to": d}),
        ("/api/reports/issued-vs-consumed/", {"date_from": d, "date_to": d}),
        (
            "/api/reports/item-ledger/",
            {"date_from": d, "date_to": d, "item": rice.pk, "location": "store"},
        ),
        ("/api/reports/losses/", {"date_from": d, "date_to": d}),
    ]


def test_ac10_only_admin_reaches_reports_and_exports(api, admin, store, mess, rice):
    for url, params in _report_requests(rice):
        assert api.get(url, params).status_code == 401
        assert store.get(url, params).status_code == 403
        assert mess.get(url, params).status_code == 403
        assert admin.get(url, params).status_code == 200

        if "dashboard" not in url:
            for fmt in ("csv", "xlsx", "pdf"):
                export_params = {**params, "export": fmt}
                assert api.get(url, export_params).status_code == 401
                assert store.get(url, export_params).status_code == 403
                assert mess.get(url, export_params).status_code == 403
                assert admin.get(url, export_params).status_code == 200
