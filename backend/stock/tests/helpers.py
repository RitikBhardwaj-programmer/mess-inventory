"""URLs and short ways to make stock entries through the API."""

import datetime
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from django.utils import timezone

STOCK = "/api/stock/"
RECEIPTS = f"{STOCK}receipts/"
ISSUES = f"{STOCK}issues/"
RETURNS = f"{STOCK}returns/"
CONSUMPTION = f"{STOCK}consumption/"
WASTAGE = f"{STOCK}wastage/"
ADJUSTMENTS = f"{STOCK}adjustments/"
MOVEMENTS = f"{STOCK}movements/"
STORE_BALANCE = f"{STOCK}balances/store/"


def mess_balance_url(mess):
    return f"{STOCK}balances/messes/{mess.pk}/"


def days_ago(days):
    return (timezone.localdate() - timedelta(days=days)).isoformat()


def entry(rows, **fields):
    """A request body. `rows` is {item: quantity} or a list of row dicts."""
    if isinstance(rows, dict):
        rows = [{"item": item.pk, "quantity": str(qty)} for item, qty in rows.items()]
    return {"request_id": str(uuid4()), "date": days_ago(0), "rows": rows, **fields}


def post(client, url, body=None, expect=None):
    response = client.post(url, body or {}, format="json")
    if expect is not None:
        assert response.status_code == expect, response.content
    return response


def save(client, url, rows, **fields):
    """Save a valid entry and return its movements."""
    return post(client, url, entry(rows, **fields), expect=201).json()["movements"]


def through_service(user, kind, rows, *, date=None, note="", mess=None, vendor=None):
    """Save an entry that the API no longer allows (an older date, a mess adjustment): through
    the service, as the demo seed and rows from before the rule do. Returns the rows as the API
    shows them.

    `kind` is "receipt", "issue", "return", "consumption", "wastage" or "adjustment". `rows` is
    {item: quantity} or a list of row dicts with item objects.
    """
    from stock import serializers, services

    if isinstance(rows, dict):
        rows = [{"item": item, "quantity": Decimal(str(qty))} for item, qty in rows.items()]
    if isinstance(date, str):
        date = datetime.date.fromisoformat(date)
    data = {
        "request_id": uuid4(),
        "date": date or timezone.localdate(),
        "note": note,
        "rows": rows,
    }
    if kind == "receipt":
        result = services.receipt(user, {**data, "vendor": vendor, "invoice_no": ""})
    elif kind == "issue":
        result = services.issue(user, {**data, "mess": mess})
    else:
        service = {
            "return": services.return_stock,
            "consumption": services.consume,
            "wastage": services.waste,
            "adjustment": services.adjust,
        }[kind]
        result = service(user, mess, data)
    movements, _ = result
    return serializers.MovementSerializer(movements, many=True).data


def correction(reason="typing mistake", replacement=None, **fields):
    return {
        "request_id": str(uuid4()),
        "reason": reason,
        "replacement": replacement,
        **fields,
    }


def in_stock(client, url):
    """{item name: quantity} of the items that a balance endpoint shows with stock."""
    response = client.get(url, {"in_stock": "true"})
    assert response.status_code == 200, response.content
    return {row["item_name"]: Decimal(row["balance"]) for row in response.json()}
