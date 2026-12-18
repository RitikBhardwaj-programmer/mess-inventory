"""The stock service: all balance maths, and the only code that writes the ledger.

Every write runs in one transaction and locks in this order, so that two writes cannot deadlock:
request UUID, mess or vendor, items (by id), movement, units (by id). Changes to user accounts
lock users before the mess (accounts/services.py); a stock write locks no user, but its foreign
key check needs a key lock on its own user at commit. The item lock is what makes
the stock check safe: two writes for one item run one after the other, and the second one sees
the balance that the first one left.
"""

import json
from datetime import timedelta
from decimal import Decimal

from django.core.serializers.json import DjangoJSONEncoder
from django.db import IntegrityError, models, transaction
from django.db.models import Case, F, Q, Sum, When
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from accounts.models import User
from catalog.models import Item, Mess, Unit, Vendor
from stock.models import MovementEvent, StockMovement, StockRequest
from stock.permissions import HANDOVER_TYPES, may_correct

Type = StockMovement.Type
Status = StockMovement.Status
Direction = StockMovement.Direction

# The location "central store". A mess is the other kind of location.
STORE = "STORE"

BACKDATE_DAYS = 3
LOST_IN_TRANSIT = "lost in transit"
REQUEST_ID_CONSTRAINT = "stock_request_id_unique"

# What the replacement in a correction can change, besides item, quantity and date.
REPLACEMENT_FIELDS = {
    Type.RECEIPT: {"vendor", "invoice_no"},
    Type.ISSUE: {"mess"},
    Type.RETURN: set(),
    Type.CONSUME: set(),
    Type.WASTE: {"reason"},
    Type.ADJUST: {"direction", "reason"},
}


# --- Balances ---


def _adds_and_takes(location, prefix=""):
    """Two conditions: the rows that add to the stock of `location`, and those that take from it.

    This is the table "Stock rules" of the spec (section 5), without reversals.
    """

    def q(**conditions):
        return Q(**{prefix + name: value for name, value in conditions.items()})

    not_cancelled = [Status.PENDING, Status.ACCEPTED, Status.DISPUTED]

    if location == STORE:
        own = q(mess__isnull=True)
        adds = q(type=Type.RECEIPT) | q(type=Type.RETURN, status=Status.ACCEPTED)
        takes = q(type=Type.ISSUE, status__in=not_cancelled) | (own & q(type=Type.WASTE))
    elif isinstance(location, Mess):
        own = q(mess=location)
        adds = own & q(type=Type.ISSUE, status=Status.ACCEPTED)
        takes = own & (
            q(type=Type.RETURN, status__in=not_cancelled) | q(type__in=[Type.CONSUME, Type.WASTE])
        )
    else:
        raise TypeError("A location is STORE or a Mess.")

    adds |= own & q(type=Type.ADJUST, direction=Direction.INCREASE)
    takes |= own & q(type=Type.ADJUST, direction=Direction.DECREASE)
    return adds, takes


def effect_on(location):
    """An expression for querysets: how much a row changes the stock of `location`.

    A reversal has the opposite effect of the row that it reverses.
    """
    adds, takes = _adds_and_takes(location)
    reversed_adds, reversed_takes = _adds_and_takes(location, "reverses__")
    return Case(
        When(adds | reversed_takes, then=F("quantity")),
        When(takes | reversed_adds, then=-F("quantity")),
        default=Decimal("0"),
        output_field=models.DecimalField(max_digits=12, decimal_places=3),
    )


def balance(item, location):
    """The current stock of one item at STORE or at a Mess."""
    total = StockMovement.objects.filter(item=item).aggregate(total=Sum(effect_on(location)))
    return total["total"] or Decimal("0")


def balances(location):
    """The current stock at one location as {item id: quantity}, for items with any movement."""
    rows = StockMovement.objects.order_by().values("item").annotate(total=Sum(effect_on(location)))
    return {row["item"]: row["total"] for row in rows}


def _locations(movement):
    """Every location that a movement can touch."""
    base = movement.reverses or movement
    if base.mess is None:
        return [STORE]
    if base.type in HANDOVER_TYPES:
        return [STORE, base.mess]
    return [base.mess]


def _takes_from(movement):
    """The location that a new row takes stock from at once, or None."""
    if movement.type == Type.ISSUE:
        return STORE
    if movement.type in (Type.RETURN, Type.CONSUME, Type.WASTE) or (
        movement.type == Type.ADJUST and movement.direction == Direction.DECREASE
    ):
        return movement.mess or STORE
    return None


def _amount(quantity, item):
    return f"{format(quantity.normalize(), 'f')} {item.unit.code}"


# --- Checks and locks ---


def today():
    """The date in TIME_ZONE, which is Asia/Kolkata."""
    return timezone.localdate()


def _is_backdated(date):
    """More than 3 days ago: only the Admin can use such a date, and only with a note."""
    return date < today() - timedelta(days=BACKDATE_DAYS)


# What a manager reads when a date is more than 3 days back.
# New entries: the API refuses the Admin (views), so nobody records an older entry (user decision
# 2026-12-18). Only seed data and tests reach an older entry date, through the service.
ENTRY_TOO_OLD = "Older entries cannot be recorded."
# Corrections: the Admin corrects an older row, with a note.
CORRECTION_TOO_OLD = "Ask the Admin to correct it."


def _check_date(actor, date, note, too_old=CORRECTION_TOO_OLD):
    if date > today():
        raise ValidationError({"date": ["The date cannot be in the future."]})
    if not _is_backdated(date):
        return
    if actor.role != User.Role.ADMIN:
        raise ValidationError(
            {"date": [f"The date can be at most {BACKDATE_DAYS} days ago. {too_old}"]}
        )
    if not note:
        raise ValidationError({"note": ["A note is required for an older date."]})


def _lock_active(model, pk, field):
    """A vendor or mess for a new entry, locked so that nobody switches it off meanwhile."""
    instance = model.objects.select_for_update(no_key=True).get(pk=pk)
    if not instance.is_active:
        raise ValidationError({field: [f"This {field} is inactive."]})
    return instance


def _lock_items(pks):
    """Locked by id, always in the same order, and read after the lock."""
    return {
        item.pk: item for item in Item.objects.select_for_update().filter(pk__in=pks).order_by("pk")
    }


def _lock_movement(movements, pk, *other_items):
    """A movement of the queryset `movements` with its item locked first; 404 if not in it.

    `other_items` are further item ids that the caller needs; all items are locked together.
    Returns the movement and the locked items.
    """
    item_id = get_object_or_404(movements, pk=pk).item_id
    items = _lock_items({item_id, *other_items})
    # `of`: the queryset can join the reversed row, which needs no lock.
    movement = get_object_or_404(movements.select_for_update(of=("self",)), pk=pk)
    movement.item = items[item_id]
    return movement, items


def _whole_number_units(quantities):
    """The ids of the units that refuse a decimal quantity used in `quantities`.

    `quantities` are (locked item, quantity) pairs. Only units with a decimal quantity are locked:
    the lock makes `catalog` wait when it switches `allows_decimal` off at the same moment.
    """
    unit_ids = {item.unit_id for item, quantity in quantities if quantity % 1}
    units = Unit.objects.select_for_update(no_key=True).filter(pk__in=unit_ids).order_by("pk")
    return {unit.pk for unit in units if not unit.allows_decimal}


def _row_errors(row, whole_number_units):
    """The errors of one unsaved row, apart from the stock check."""
    errors = {}
    if row.quantity % 1 and row.item.unit_id in whole_number_units:
        errors["quantity"] = [f"Enter a whole number: the unit is {row.item.unit.code}."]
    if row.type == Type.CONSUME:
        # The item lock makes this check safe against a second save.
        same_day = StockMovement.objects.filter(
            type=Type.CONSUME,
            mess=row.mess,
            item=row.item,
            date=row.date,
            reversal__isnull=True,
        )
        if same_day.exists():
            errors["item"] = [
                "This date already has a consumption entry for this item. Correct that entry."
            ]
    return errors


def _refuse_negative(movements):
    """Call it after the rows are saved; raising here rolls them back."""
    for item, location in {
        (movement.item, location) for movement in movements for location in _locations(movement)
    }:
        stock = balance(item, location)
        if stock < 0:
            place = "the store" if location == STORE else location.name
            raise ValidationError(
                {"detail": f"This would leave {item.name} in {place} at {_amount(stock, item)}."}
            )


# --- Writing rows ---


class _PayloadEncoder(DjangoJSONEncoder):
    def default(self, value):
        return value.pk if isinstance(value, models.Model) else super().default(value)


def _once(actor, action, data, write):
    """Run `write(request)` in a transaction, at most once per `data["request_id"]`.

    `data` must name the location of the rows, because the user can get another mess between
    two requests and must not see the rows of the old one.

    Returns (movements of the request, created). The unique request row comes first: a second
    save with the same UUID waits there until the first one ends. Then it gets the first result,
    or runs itself if the first one failed.
    """
    payload = json.loads(json.dumps(data, cls=_PayloadEncoder))
    try:
        with transaction.atomic():
            request = StockRequest.objects.create(
                request_id=data["request_id"], action=action, payload=payload, created_by=actor
            )
            write(request)
            return request.movements.order_by("pk"), True
    except IntegrityError as exc:
        diagnostics = getattr(exc.__cause__, "diag", None)
        if getattr(diagnostics, "constraint_name", None) != REQUEST_ID_CONSTRAINT:
            raise

    first = StockRequest.objects.get(request_id=data["request_id"])
    if (first.created_by_id, first.action, first.payload) != (actor.pk, action, payload):
        raise ValidationError({"request_id": ["This ID was already used for another entry."]})
    return first.movements.order_by("pk"), False


def _add(request, **fields):
    """Save one new ledger row. `request` carries who did it."""
    return StockMovement.objects.create(request=request, created_by=request.created_by, **fields)


def _add_entry(request, data, *, type, needs_active_item=False, **shared):
    """Save one row per entry of `data["rows"]`, or none.

    The errors are {"rows": {index: {field: [...]}}}, the same shape as the serializer's.
    """
    _check_date(request.created_by, data["date"], data["note"], too_old=ENTRY_TOO_OLD)
    items = _lock_items({row["item"].pk for row in data["rows"]})
    rows = []
    for entry in data["rows"]:
        fields = {**entry, "item": items[entry["item"].pk]}
        rows.append(
            StockMovement(type=type, date=data["date"], note=data["note"], **shared, **fields)
        )
    whole_number_units = _whole_number_units([(row.item, row.quantity) for row in rows])

    errors, seen = {}, set()
    for index, row in enumerate(rows):
        row_errors = _row_errors(row, whole_number_units)
        if needs_active_item and not row.item.is_active:
            row_errors["item"] = ["This item is inactive."]
        if row.item.pk in seen:
            row_errors["item"] = ["This item is in the list twice."]
        seen.add(row.item.pk)
        source = _takes_from(row)
        if source is not None and not row_errors:
            stock = balance(row.item, source)
            if row.quantity > stock:
                row_errors["quantity"] = [f"Only {_amount(stock, row.item)} in stock."]
        if row_errors:
            errors[index] = row_errors
    if errors:
        raise ValidationError({"rows": errors})

    for row in rows:
        row.request, row.created_by = request, request.created_by
        row.save(force_insert=True)


def receipt(actor, data):
    def write(request):
        vendor = _lock_active(Vendor, data["vendor"].pk, "vendor")
        _add_entry(
            request,
            data,
            type=Type.RECEIPT,
            needs_active_item=True,
            vendor=vendor,
            invoice_no=data["invoice_no"],
        )

    return _once(actor, "RECEIPT", data, write)


def issue(actor, data):
    """The stock leaves the store now and enters the mess when the mess accepts."""

    def write(request):
        mess = _lock_active(Mess, data["mess"].pk, "mess")
        _add_entry(
            request,
            data,
            type=Type.ISSUE,
            needs_active_item=True,
            mess=mess,
            status=Status.PENDING,
        )

    return _once(actor, "ISSUE", data, write)


def return_stock(actor, mess, data):
    """The stock leaves the mess now and enters the store when the store accepts."""

    def write(request):
        _add_entry(request, data, type=Type.RETURN, mess=mess, status=Status.PENDING)

    return _once(actor, "RETURN", {**data, "mess": mess}, write)


def consume(actor, mess, data):
    def write(request):
        _add_entry(request, data, type=Type.CONSUME, mess=mess)

    return _once(actor, "CONSUME", {**data, "mess": mess}, write)


def waste(actor, mess, data):
    """`mess` is None for the store. Each row has its own reason."""

    def write(request):
        _add_entry(request, data, type=Type.WASTE, mess=mess)

    return _once(actor, "WASTE", {**data, "mess": mess}, write)


def adjust(actor, mess, data):
    """`mess` is None for the store. Each row has a direction and a reason."""

    def write(request):
        _add_entry(request, data, type=Type.ADJUST, mess=mess)

    return _once(actor, "ADJUST", {**data, "mess": mess}, write)


# --- Status of an issue or a return ---
#
# `movements` is always the queryset that the actor can see, cut down to one type. The same
# functions serve issues and returns: only who may call them differs, which the views decide.


def _set_status(movement, status, actor, note):
    before = movement.status
    movement.status = status
    movement.save(update_fields=["status"])
    MovementEvent.objects.create(
        movement=movement, actor=actor, from_status=before, to_status=status, note=note
    )


def _require_status(movement, status):
    if movement.status != status:
        kind = movement.get_type_display().lower()
        label = movement.get_status_display().lower()
        raise ValidationError({"detail": f"This {kind} is {label}, not {status.lower()}."})


def _change_status(movements, pk, actor, note, *, before, after):
    with transaction.atomic():
        movement, _ = _lock_movement(movements, pk)
        _require_status(movement, before)
        _set_status(movement, after, actor, note)
    return movement


def accept(actor, movements, pk, note=""):
    return _change_status(movements, pk, actor, note, before=Status.PENDING, after=Status.ACCEPTED)


def dispute(actor, movements, pk, note):
    return _change_status(movements, pk, actor, note, before=Status.PENDING, after=Status.DISPUTED)


def cancel(actor, movements, pk, note=""):
    """Take back a pending issue or return. The full quantity goes back to where it came from."""
    with transaction.atomic():
        movement, _ = _lock_movement(movements, pk)
        if movement.status == Status.DISPUTED and actor.role != User.Role.ADMIN:
            raise PermissionDenied("Only the Admin can resolve a dispute.")
        _require_status(movement, Status.PENDING)
        _set_status(movement, Status.CANCELLED, actor, note)
    return movement


def resolve_cancel(actor, movements, pk, note):
    """Admin: the sender was wrong. The full quantity goes back to the sender."""
    return _change_status(
        movements, pk, actor, note, before=Status.DISPUTED, after=Status.CANCELLED
    )


def resolve_confirm(actor, movements, pk, note):
    """Admin: the receiver was wrong. The full quantity enters the receiver's stock."""
    return _change_status(movements, pk, actor, note, before=Status.DISPUTED, after=Status.ACCEPTED)


def resolve_loss(actor, issues, pk, data):
    """Admin: goods of a disputed issue were lost in transit.

    Cancels the issue, issues the received quantity again (already accepted, because the mess
    stated it) and writes the rest off as store wastage. All rows have the date of the issue, so
    the totals of that day stay right. If nothing arrived, there is no second issue.
    """
    received, note = data["received_quantity"], data["note"]

    def write(request):
        disputed, _ = _lock_movement(issues, pk)
        _require_status(disputed, Status.DISPUTED)
        if received >= disputed.quantity:
            raise ValidationError(
                {
                    "received_quantity": [
                        "Enter less than the issued quantity, or confirm the issue."
                    ]
                }
            )
        if _whole_number_units([(disputed.item, received)]):
            raise ValidationError(
                {
                    "received_quantity": [
                        f"Enter a whole number: the unit is {disputed.item.unit.code}."
                    ]
                }
            )

        _set_status(disputed, Status.CANCELLED, actor, note)
        shared = {
            "item": disputed.item,
            "date": disputed.date,
            "note": note,
            "disputed_issue": disputed,
        }
        if received:
            reissue = _add(
                request,
                type=Type.ISSUE,
                quantity=received,
                mess=disputed.mess,
                status=Status.ACCEPTED,
                **shared,
            )
            MovementEvent.objects.create(
                movement=reissue, actor=actor, to_status=Status.ACCEPTED, note=note
            )
        _add(
            request,
            type=Type.WASTE,
            quantity=disputed.quantity - received,
            reason=LOST_IN_TRANSIT,
            **shared,
        )

    return _once(actor, "RESOLVE_LOSS", {**data, "movement": pk}, write)


# --- Correct ---


def _replacement(target, changes, note):
    """The unsaved row that replaces `target`: a copy with `changes`."""
    fields = {
        "type": target.type,
        "item": target.item,
        "quantity": target.quantity,
        "mess": target.mess,
        "date": target.date,
        "direction": target.direction,
        "vendor": target.vendor,
        "invoice_no": target.invoice_no,
        "reason": target.reason,
        "note": note,
        # A corrected loss stays linked to its dispute.
        "disputed_issue": target.disputed_issue if target.type == Type.WASTE else None,
    }
    row = StockMovement(**{**fields, **changes})
    if row.type in HANDOVER_TYPES:
        # Only the Admin corrects a handover, and only an accepted one. The other side has
        # confirmed this item at this mess, so a new quantity or date counts at once. Another
        # item or mess needs a new confirmation.
        confirmed = (row.item_id, row.mess_id) == (target.item_id, target.mess_id)
        row.status = Status.ACCEPTED if confirmed else Status.PENDING
    return row


def check_correctable(actor, target, fields):
    """Whether `actor` can correct `target`, which they can see, by changing these fields.

    The view calls it before it looks up any id in the request. Otherwise the answer would show a
    Mess Manager whether another mess or a vendor exists. It needs no lock: only the status of a
    row can change.
    """
    if target.type == Type.REVERSAL:
        raise ValidationError({"detail": "A reversal cannot be corrected."})
    if not may_correct(actor, target):
        raise PermissionDenied("Your role cannot correct this entry.")
    allowed = {"item", "quantity", "date"} | REPLACEMENT_FIELDS[target.type]
    unused = {
        name: [f"A {target.get_type_display().lower()} does not use this field."]
        for name in fields
        if name not in allowed
    }
    if unused:
        raise ValidationError({"replacement": unused})


def correct(actor, movements, pk, data):
    """Reverse a row and, if `data["replacement"]` is given, enter the right one.

    `movements` is the queryset that the actor can see. The balances are checked once, after both
    rows: otherwise a receipt of 100 kg, of which 80 kg are gone, could not become 90 kg.
    """
    changes = dict(data["replacement"] or {})
    note = data["note"]

    def write(request):
        seen = get_object_or_404(movements, pk=pk)
        check_correctable(actor, seen, changes)

        # New entries need an active vendor, mess and item, but a correction may keep the
        # inactive ones of the old row. So only a changed one is checked.
        for field, model in (("vendor", Vendor), ("mess", Mess)):
            if field in changes and changes[field].pk != getattr(seen, f"{field}_id"):
                changes[field] = _lock_active(model, changes[field].pk, field)

        other_items = [changes["item"].pk] if "item" in changes else []
        target, items = _lock_movement(movements, pk, *other_items)
        if StockMovement.objects.filter(reverses=target).exists():
            raise ValidationError({"detail": "This entry is already corrected."})
        if target.type in HANDOVER_TYPES and target.status != Status.ACCEPTED:
            raise ValidationError(
                {
                    "detail": f"This {target.get_type_display().lower()} is "
                    f"{target.get_status_display().lower()}. Only an accepted one can be corrected."
                }
            )
        _check_date(actor, target.date, note)

        saved = [
            _add(
                request,
                type=Type.REVERSAL,
                item=target.item,
                quantity=target.quantity,
                mess=target.mess,
                date=target.date,
                reason=data["reason"],
                note=note,
                reverses=target,
            )
        ]
        if changes:
            if "item" in changes:
                changes["item"] = items[changes["item"].pk]
            row = _replacement(target, changes, note)
            _check_date(actor, row.date, note)
            errors = _row_errors(row, _whole_number_units([(row.item, row.quantity)]))
            if (
                row.type in (Type.RECEIPT, Type.ISSUE)
                and row.item != target.item
                and not row.item.is_active
            ):
                errors["item"] = ["This item is inactive."]
            if errors:
                raise ValidationError({"replacement": errors})
            row.request, row.created_by = request, actor
            row.save(force_insert=True)
            saved.append(row)
            if row.status == Status.ACCEPTED:
                # Otherwise the history would look as if the other side accepted this row.
                MovementEvent.objects.create(
                    movement=row,
                    actor=actor,
                    to_status=Status.ACCEPTED,
                    note=f"Accepted by the Admin's correction of entry #{target.pk}: "
                    f"{data['reason']}",
                )
        _refuse_negative(saved)

    return _once(actor, "CORRECT", {**data, "movement": pk}, write)
