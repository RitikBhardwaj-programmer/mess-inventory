"""Read-only report queries. All balance maths use `stock.services.effect_on`."""

from datetime import date
from decimal import Decimal

from django.db.models import Q, Sum
from django.db.models.functions import Coalesce

from catalog.models import Category, Item, Mess
from reports.tables import Column, Report, Section, display_name
from stock.models import StockMovement
from stock.services import STORE, effect_on

Type = StockMovement.Type
Status = StockMovement.Status
NOT_CANCELLED = [Status.PENDING, Status.ACCEPTED, Status.DISPUTED]


def _in_force():
    """Rows that have not been reversed, and are not reversals themselves."""
    return StockMovement.objects.filter(reversal__isnull=True).exclude(type=Type.REVERSAL)


def _apply_filters(
    qs,
    *,
    date_from: date,
    date_to: date,
    mess: Mess | None = None,
    location: str | Mess | None = None,
    item: Item | None = None,
    category: Category | None = None,
):
    qs = qs.filter(date__range=(date_from, date_to))
    if mess is not None:
        qs = qs.filter(mess=mess)
    if location is not None:
        if location == STORE:
            qs = qs.filter(mess__isnull=True)
        else:
            qs = qs.filter(mess=location)
    if item is not None:
        qs = qs.filter(item=item)
    if category is not None:
        qs = qs.filter(item__category=category)
    return qs


def _readable_filters(
    *,
    mess: Mess | None = None,
    location: str | Mess | None = None,
    item: Item | None = None,
    category: Category | None = None,
) -> list[dict[str, str]]:
    filters = []
    if mess is not None:
        filters.append({"label": "Mess", "value": mess.name})
    if location is not None:
        filters.append(
            {"label": "Location", "value": "Store" if location == STORE else location.name}
        )
    if item is not None:
        filters.append({"label": "Item", "value": f"{item.name} ({item.unit.code})"})
    if category is not None:
        filters.append({"label": "Category", "value": category.name})
    return filters


def _item_by_mess_matrix(qs, *, mess: Mess | None, section_title: str) -> Section:
    """Build an item × mess matrix with a per-row total column."""
    agg = (
        qs.values("item", "item__name", "item__unit__code", "mess", "mess__name")
        .annotate(total=Sum("quantity"))
        .order_by("item__name", "item", "mess__name", "mess")
    )

    items: dict[int, tuple[str, str]] = {}
    messes: dict[int, str] = {}
    values: dict[tuple[int, int], Decimal] = {}
    for entry in agg:
        qty = entry["total"] or Decimal("0")
        if qty == 0:
            continue
        item_id = entry["item"]
        mess_id = entry["mess"]
        items[item_id] = (entry["item__name"], entry["item__unit__code"])
        messes[mess_id] = entry["mess__name"]
        values[(item_id, mess_id)] = qty

    if mess is not None:
        mess_columns = [(mess.pk, mess.name)]
    else:
        mess_columns = sorted(messes.items(), key=lambda pair: (pair[1], pair[0]))

    columns = [
        Column(key="item_name", label="Item", kind="text"),
        Column(key="unit_code", label="Unit", kind="text"),
        *[Column(key=f"mess_{mid}", label=mname, kind="quantity") for mid, mname in mess_columns],
        Column(key="total", label="Total", kind="quantity"),
    ]

    rows = []
    for item_id, (item_name, unit_code) in sorted(
        items.items(), key=lambda pair: (pair[1][0], pair[0])
    ):
        row: dict[str, object] = {"item_name": item_name, "unit_code": unit_code}
        row_total = Decimal("0")
        for mess_id, _ in mess_columns:
            qty = values.get((item_id, mess_id), Decimal("0"))
            row[f"mess_{mess_id}"] = qty
            row_total += qty
        if row_total == 0:
            continue
        row["total"] = row_total
        rows.append(row)

    return Section(title=section_title, columns=columns, rows=rows)


def issue_report(
    *,
    date_from: date,
    date_to: date,
    mess: Mess | None = None,
    item: Item | None = None,
    category: Category | None = None,
) -> Report:
    base = _apply_filters(
        _in_force().filter(type=Type.ISSUE),
        date_from=date_from,
        date_to=date_to,
        mess=mess,
        item=item,
        category=category,
    )
    active_issues = base.filter(status__in=[Status.PENDING, Status.ACCEPTED])
    disputed_count = base.filter(status=Status.DISPUTED).count()
    section = _item_by_mess_matrix(
        active_issues, mess=mess, section_title="Issues by item and mess"
    )
    return Report(
        title="Issue Report",
        slug="issue-report",
        date_from=date_from,
        date_to=date_to,
        filters=_readable_filters(mess=mess, item=item, category=category),
        notes=[f"Disputed issues are not included: {disputed_count}"],
        sections=[section],
    )


def consumption_report(
    *,
    date_from: date,
    date_to: date,
    mess: Mess | None = None,
    item: Item | None = None,
    category: Category | None = None,
) -> Report:
    qs = _apply_filters(
        _in_force().filter(type=Type.CONSUME),
        date_from=date_from,
        date_to=date_to,
        mess=mess,
        item=item,
        category=category,
    )
    section = _item_by_mess_matrix(qs, mess=mess, section_title="Consumption by item and mess")
    return Report(
        title="Consumption Report",
        slug="consumption-report",
        date_from=date_from,
        date_to=date_to,
        filters=_readable_filters(mess=mess, item=item, category=category),
        notes=[],
        sections=[section],
    )


def issued_vs_consumed_report(
    *,
    date_from: date,
    date_to: date,
    mess: Mess | None = None,
    item: Item | None = None,
    category: Category | None = None,
) -> Report:
    relevant = (
        Q(type=Type.ISSUE, status=Status.ACCEPTED)
        | Q(type=Type.RETURN, status__in=NOT_CANCELLED)
        | Q(type__in=[Type.CONSUME, Type.WASTE])
    )
    qs = _apply_filters(
        _in_force().filter(mess__isnull=False).filter(relevant),
        date_from=date_from,
        date_to=date_to,
        mess=mess,
        item=item,
        category=category,
    )
    zero = Decimal("0")
    agg = (
        qs.values("mess", "mess__name", "item", "item__name", "item__unit__code")
        .annotate(
            issued=Coalesce(
                Sum("quantity", filter=Q(type=Type.ISSUE, status=Status.ACCEPTED)), zero
            ),
            returned=Coalesce(
                Sum("quantity", filter=Q(type=Type.RETURN, status__in=NOT_CANCELLED)), zero
            ),
            consumed=Coalesce(Sum("quantity", filter=Q(type=Type.CONSUME)), zero),
            wasted=Coalesce(Sum("quantity", filter=Q(type=Type.WASTE)), zero),
        )
        .order_by("mess__name", "mess", "item__name", "item")
    )

    columns = [
        Column(key="mess_name", label="Mess", kind="text"),
        Column(key="item_name", label="Item", kind="text"),
        Column(key="unit_code", label="Unit", kind="text"),
        Column(key="issued", label="Issued", kind="quantity"),
        Column(key="returned", label="Returned", kind="quantity"),
        Column(key="consumed", label="Consumed", kind="quantity"),
        Column(key="wasted", label="Wasted", kind="quantity"),
        Column(key="difference", label="Difference", kind="quantity"),
    ]

    rows = []
    for entry in agg:
        issued = entry["issued"]
        returned = entry["returned"]
        consumed = entry["consumed"]
        wasted = entry["wasted"]
        rows.append(
            {
                "mess_name": entry["mess__name"],
                "item_name": entry["item__name"],
                "unit_code": entry["item__unit__code"],
                "issued": issued,
                "returned": returned,
                "consumed": consumed,
                "wasted": wasted,
                "difference": issued - returned - consumed - wasted,
            }
        )

    return Report(
        title="Issued vs Consumed Report",
        slug="issued-vs-consumed",
        date_from=date_from,
        date_to=date_to,
        filters=_readable_filters(mess=mess, item=item, category=category),
        notes=[
            "The difference is not the stock: stock from before the first date and adjustments "
            "are not in this table."
        ],
        sections=[Section(title="Issued vs consumed by mess and item", columns=columns, rows=rows)],
    )


def losses_report(
    *,
    date_from: date,
    date_to: date,
    location: str | Mess | None = None,
    item: Item | None = None,
    category: Category | None = None,
) -> Report:
    movements = (
        _apply_filters(
            _in_force().filter(type=Type.WASTE),
            date_from=date_from,
            date_to=date_to,
            location=location,
            item=item,
            category=category,
        )
        .select_related("mess", "item__unit", "created_by")
        .order_by("date", "id")
    )

    grouped: dict[tuple[str, int], dict[str, object]] = {}
    detail_rows = []
    for movement in movements:
        clean_reason = movement.reason.strip()
        reason_key = clean_reason.lower()
        group_key = (reason_key, movement.item_id)
        if group_key not in grouped:
            grouped[group_key] = {
                "reason_key": reason_key,
                "reason": clean_reason,
                "item_id": movement.item_id,
                "item_name": movement.item.name,
                "unit_code": movement.item.unit.code,
                "quantity": Decimal("0"),
            }
        grouped[group_key]["quantity"] = grouped[group_key]["quantity"] + movement.quantity

        detail_rows.append(
            {
                "date": movement.date,
                "location": "Store" if movement.mess is None else movement.mess.name,
                "item_name": movement.item.name,
                "quantity": movement.quantity,
                "unit_code": movement.item.unit.code,
                "reason": clean_reason,
                "disputed_issue": (
                    str(movement.disputed_issue_id) if movement.disputed_issue_id else ""
                ),
                "recorded_by": display_name(movement.created_by),
            }
        )

    totals_rows = [
        {
            "reason": entry["reason"],
            "item_name": entry["item_name"],
            "unit_code": entry["unit_code"],
            "quantity": entry["quantity"],
        }
        for entry in sorted(
            grouped.values(),
            key=lambda e: (str(e["reason_key"]), str(e["item_name"]), int(e["item_id"])),
        )
    ]

    totals_columns = [
        Column(key="reason", label="Reason", kind="text"),
        Column(key="item_name", label="Item", kind="text"),
        Column(key="unit_code", label="Unit", kind="text"),
        Column(key="quantity", label="Quantity", kind="quantity"),
    ]
    detail_columns = [
        Column(key="date", label="Date", kind="date"),
        Column(key="location", label="Location", kind="text"),
        Column(key="item_name", label="Item", kind="text"),
        Column(key="quantity", label="Quantity", kind="quantity"),
        Column(key="unit_code", label="Unit", kind="text"),
        Column(key="reason", label="Reason", kind="text"),
        Column(key="disputed_issue", label="Disputed issue", kind="text"),
        Column(key="recorded_by", label="Recorded by", kind="text"),
    ]

    return Report(
        title="Losses Report",
        slug="losses-report",
        date_from=date_from,
        date_to=date_to,
        filters=_readable_filters(location=location, item=item, category=category),
        notes=[],
        sections=[
            Section(title="Totals by reason and item", columns=totals_columns, rows=totals_rows),
            Section(title="Loss entries", columns=detail_columns, rows=detail_rows),
        ],
    )


def _other_side(movement: StockMovement, location: str | Mess) -> str:
    base = movement.reverses or movement
    if location == STORE:
        if base.type == Type.RECEIPT:
            return base.vendor.name if base.vendor else ""
        if base.type in (Type.ISSUE, Type.RETURN):
            return base.mess.name if base.mess else ""
        return ""
    if base.type in (Type.ISSUE, Type.RETURN):
        return "Store"
    return ""


def item_ledger_report(
    *,
    date_from: date,
    date_to: date,
    item: Item,
    location: str | Mess,
) -> Report:
    opening_agg = StockMovement.objects.filter(item=item, date__lt=date_from).aggregate(
        total=Sum(effect_on(location))
    )
    opening_balance = opening_agg["total"] or Decimal("0")

    movements = (
        StockMovement.objects.filter(item=item, date__range=(date_from, date_to))
        .annotate(effect=effect_on(location))
        .exclude(effect=Decimal("0"))
        .select_related("mess", "vendor", "created_by", "reverses__mess", "reverses__vendor")
        .order_by("date", "id")
    )

    running = opening_balance
    has_negative_day = opening_balance < 0
    rows: list[dict[str, object]] = [
        {
            "date": None,
            "entry_number": "",
            "type": "Opening balance",
            "other_side": "",
            "qty_in": None,
            "qty_out": None,
            "balance": opening_balance,
            "recorded_by": "",
        }
    ]

    for movement in movements:
        effect = movement.effect
        running += effect
        if running < 0:
            has_negative_day = True
        rows.append(
            {
                "date": movement.date,
                "entry_number": str(movement.pk),
                "type": movement.get_type_display(),
                "other_side": _other_side(movement, location),
                "qty_in": effect if effect > 0 else None,
                "qty_out": -effect if effect < 0 else None,
                "balance": running,
                "recorded_by": display_name(movement.created_by),
            }
        )

    rows.append(
        {
            "date": None,
            "entry_number": "",
            "type": "Closing balance",
            "other_side": "",
            "qty_in": None,
            "qty_out": None,
            "balance": running,
            "recorded_by": "",
        }
    )

    columns = [
        Column(key="date", label="Date", kind="date"),
        Column(key="entry_number", label="Entry #", kind="text"),
        Column(key="type", label="Type", kind="text"),
        Column(key="other_side", label="Other side", kind="text"),
        Column(key="qty_in", label="In", kind="quantity"),
        Column(key="qty_out", label="Out", kind="quantity"),
        Column(key="balance", label="Balance", kind="quantity"),
        Column(key="recorded_by", label="Recorded by", kind="text"),
    ]

    notes = (
        ["The balance is below zero on some days, because an entry was made with an earlier date."]
        if has_negative_day
        else []
    )

    return Report(
        title="Item Ledger",
        slug="item-ledger",
        date_from=date_from,
        date_to=date_to,
        filters=_readable_filters(location=location, item=item),
        notes=notes,
        sections=[Section(title="Ledger entries", columns=columns, rows=rows)],
        extra={"has_negative_day": has_negative_day},
    )
