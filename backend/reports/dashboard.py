"""Admin dashboard summary query."""

from datetime import timedelta
from decimal import Decimal

from catalog.models import Item, Mess
from reports.tables import json_quantity
from stock.models import StockMovement
from stock.serializers import MovementSerializer
from stock.services import STORE, balances, today
from stock.views import _with_details

Type = StockMovement.Type
Status = StockMovement.Status
OLDEST_LIMIT = 10


def _movement_bucket(queryset):
    count = queryset.count()
    oldest = _with_details(queryset.order_by("date", "pk")[:OLDEST_LIMIT])
    return {
        "count": count,
        "oldest": MovementSerializer(oldest, many=True).data,
    }


def get_dashboard_data() -> dict:
    stock = balances(STORE)
    store_stock = []
    low_stock_count = 0
    for item in Item.objects.select_related("unit").order_by("name", "pk"):
        balance = stock.get(item.pk, Decimal("0"))
        if not balance and not item.is_active:
            continue
        is_low = bool(
            item.is_active and item.reorder_level is not None and balance <= item.reorder_level
        )
        if is_low:
            low_stock_count += 1
        store_stock.append(
            {
                "item": item.pk,
                "item_name": item.name,
                "unit_code": item.unit.code,
                "balance": json_quantity(balance),
                "reorder_level": json_quantity(item.reorder_level),
                "is_low": is_low,
            }
        )

    pending_issues = _movement_bucket(
        StockMovement.objects.filter(type=Type.ISSUE, status=Status.PENDING, reversal__isnull=True)
    )
    disputed = _movement_bucket(
        StockMovement.objects.filter(
            type__in=[Type.ISSUE, Type.RETURN], status=Status.DISPUTED, reversal__isnull=True
        )
    )
    pending_returns = _movement_bucket(
        StockMovement.objects.filter(type=Type.RETURN, status=Status.PENDING, reversal__isnull=True)
    )

    yesterday = today() - timedelta(days=1)
    consumed_mess_ids = StockMovement.objects.filter(
        type=Type.CONSUME,
        date=yesterday,
        reversal__isnull=True,
        mess__isnull=False,
    ).values_list("mess_id", flat=True)
    missing_messes = (
        Mess.objects.filter(is_active=True).exclude(pk__in=consumed_mess_ids).order_by("name", "pk")
    )

    return {
        "store_stock": store_stock,
        "low_stock_count": low_stock_count,
        "pending_issues": pending_issues,
        "disputed": disputed,
        "pending_returns": pending_returns,
        "messes_without_consumption_yesterday": [
            {"id": mess.pk, "name": mess.name} for mess in missing_messes
        ],
    }
