"""Transactional catalog writes, unit key sync, constraint mapping and audit logging."""

from contextlib import contextmanager
from decimal import Decimal

from django.db import IntegrityError, models, transaction
from django.db.models import ProtectedError
from django.db.models.functions import Floor
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError

from catalog.models import CatalogEvent, Category, Item, Mess, Unit, UnitKey, Vendor, clean_name
from catalog.units import normalise_unit

UNIT_KEY_CONSTRAINT = "catalog_unitkey_key_key"

CONSTRAINT_ERRORS = {
    "catalog_category_name_ci_unique": {"name": ["A category with this name already exists."]},
    "catalog_item_name_ci_unique": {"name": ["An item with this name already exists."]},
    "catalog_item_reorder_level_non_negative": {
        "reorder_level": ["Reorder level cannot be negative."]
    },
    "catalog_mess_name_ci_unique": {"name": ["A mess with this name already exists."]},
    "catalog_vendor_name_ci_unique": {"name": ["A vendor with this name already exists."]},
}

EVENT_FIELDS = {
    Unit: ("code", "name", "allows_decimal"),
    Category: ("name",),
    Item: ("name", "category", "unit", "reorder_level", "is_active"),
    Mess: ("name", "hostel_name", "is_active"),
    Vendor: ("name", "phone", "is_active"),
}


@contextmanager
def constraint_errors():
    """Turn a violated rule of CONSTRAINT_ERRORS into a 400. Use it outside `atomic()`."""
    try:
        yield
    except IntegrityError as exc:
        diagnostics = getattr(exc.__cause__, "diag", None)
        errors = CONSTRAINT_ERRORS.get(getattr(diagnostics, "constraint_name", None))
        if errors is None:
            raise
        raise ValidationError(errors) from exc


def _field_value(instance, field_name):
    field = instance._meta.get_field(field_name)
    if isinstance(field, models.ForeignKey):
        return getattr(instance, f"{field_name}_id")
    return getattr(instance, field_name)


def _json_value(value):
    if isinstance(value, Decimal):
        return str(value)
    return value


def snapshot(instance):
    """Capture the tracked field values of a catalog instance for audit diffing."""
    fields = EVENT_FIELDS[type(instance)]
    return {field: _field_value(instance, field) for field in fields}


def record_event(actor, action, instance, *, before=None, object_id=None, object_label=None):
    """Write one CatalogEvent in the current transaction."""
    after = None if action == CatalogEvent.Action.DELETE else snapshot(instance)
    if action == CatalogEvent.Action.CREATE:
        changes = {field: [None, _json_value(val)] for field, val in after.items()}
    elif action == CatalogEvent.Action.UPDATE:
        changes = {
            field: [_json_value(before[field]), _json_value(val)]
            for field, val in after.items()
            if before[field] != val
        }
    else:
        changes = {field: [_json_value(val), None] for field, val in before.items()}

    return CatalogEvent.objects.create(
        actor=actor,
        action=action,
        model_name=type(instance).__name__,
        object_id=instance.pk if object_id is None else object_id,
        object_label=str(instance) if object_label is None else object_label,
        changes=changes,
    )


def _unit_keys(code, name):
    code_key = normalise_unit(code)
    name_key = normalise_unit(name)
    errors = {}
    if not code_key:
        errors["code"] = ["Enter a valid unit code."]
    if not name_key:
        errors["name"] = ["Enter a valid unit name."]
    # Lower case can be longer than the text that the serializer measured.
    max_length = UnitKey._meta.get_field("key").max_length
    if len(code_key) > max_length:
        errors["code"] = ["This unit code is too long."]
    if len(name_key) > max_length:
        errors["name"] = ["This unit name is too long."]
    if errors:
        raise ValidationError(errors)
    return code_key, name_key


def _unit_conflict_errors(exc, code_key, name_key, *, exclude_unit_id=None):
    diagnostics = getattr(exc.__cause__, "diag", None)
    if getattr(diagnostics, "constraint_name", None) != UNIT_KEY_CONSTRAINT:
        return None
    qs = UnitKey.objects.select_related("unit").filter(key__in=[code_key, name_key])
    if exclude_unit_id is not None:
        qs = qs.exclude(unit_id=exclude_unit_id)
    existing = {uk.key: uk.unit.code for uk in qs}
    errors = {}
    if code_key in existing:
        errors["code"] = [f"Same as existing unit: {existing[code_key]}"]
    if name_key in existing:
        errors["name"] = [f"Same as existing unit: {existing[name_key]}"]
    return errors or None


def create_unit(data, actor):
    """Create a unit, its normalised UnitKey rows, and a CREATE audit event atomically."""
    code = clean_name(data["code"])
    name = clean_name(data["name"])
    code_key, name_key = _unit_keys(code, name)
    allows_decimal = data.get("allows_decimal", False)

    try:
        with transaction.atomic():
            unit = Unit.objects.create(code=code, name=name, allows_decimal=allows_decimal)
            for key in sorted({code_key, name_key}):
                UnitKey.objects.create(key=key, unit=unit)
            record_event(actor, CatalogEvent.Action.CREATE, unit)
    except IntegrityError as exc:
        errors = _unit_conflict_errors(exc, code_key, name_key)
        if errors is None:
            raise
        raise ValidationError(errors) from exc
    return unit


def _refuse_whole_numbers_only(unit):
    """`unit` must be locked: a stock write with a decimal quantity locks it too."""
    # One filter() call, so that both conditions look at the same movement.
    with_decimals = Item.objects.filter(
        unit=unit, movements__quantity__gt=Floor("movements__quantity")
    )
    if with_decimals.exists():
        raise ValidationError(
            {"allows_decimal": ["Stock movements already use decimal quantities in this unit."]}
        )


def update_unit(pk, validate, actor):
    """Update a unit, sync its UnitKey rows, and record an UPDATE audit event atomically."""
    keys_holder = {}

    try:
        with transaction.atomic():
            unit = get_object_or_404(Unit.objects.select_for_update(), pk=pk)
            before = snapshot(unit)
            data = validate(unit) if callable(validate) else validate
            new_code = clean_name(data.get("code", unit.code))
            new_name = clean_name(data.get("name", unit.name))
            code_key, name_key = _unit_keys(new_code, new_name)
            keys_holder["code_key"] = code_key
            keys_holder["name_key"] = name_key

            unit.code = new_code
            unit.name = new_name
            if "allows_decimal" in data:
                if unit.allows_decimal and not data["allows_decimal"]:
                    _refuse_whole_numbers_only(unit)
                unit.allows_decimal = data["allows_decimal"]
            unit.save()

            desired_keys = sorted({code_key, name_key})
            existing_keys = set(unit.keys.values_list("key", flat=True))
            if existing_keys != set(desired_keys):
                unit.keys.exclude(key__in=desired_keys).delete()
                for key in desired_keys:
                    if key not in existing_keys:
                        UnitKey.objects.create(key=key, unit=unit)

            record_event(actor, CatalogEvent.Action.UPDATE, unit, before=before)
    except IntegrityError as exc:
        errors = _unit_conflict_errors(
            exc,
            keys_holder.get("code_key", ""),
            keys_holder.get("name_key", ""),
            exclude_unit_id=pk,
        )
        if errors is None:
            raise
        raise ValidationError(errors) from exc
    return unit


def delete_unit(pk, actor):
    """Delete an unused unit and record a DELETE audit event, or raise 400 if used."""
    try:
        with transaction.atomic():
            unit = get_object_or_404(Unit.objects.select_for_update(), pk=pk)
            unit_id = unit.pk
            label = str(unit)
            before = snapshot(unit)
            unit.delete()
            record_event(
                actor,
                CatalogEvent.Action.DELETE,
                unit,
                before=before,
                object_id=unit_id,
                object_label=label,
            )
    except ProtectedError as exc:
        raise ValidationError(
            {"detail": "This unit is used by an item and cannot be deleted."}
        ) from exc
    except IntegrityError as exc:
        cause = exc.__cause__
        sqlstate = getattr(cause, "sqlstate", None) or getattr(cause, "pgcode", None)
        if sqlstate != "23503":
            raise
        raise ValidationError(
            {"detail": "This unit is used by an item and cannot be deleted."}
        ) from exc


def create_object(serializer_class, data, actor):
    """Validate and save a new catalog record alongside one CREATE CatalogEvent."""
    serializer = serializer_class(data=data)
    serializer.is_valid(raise_exception=True)
    with constraint_errors(), transaction.atomic():
        instance = serializer.save()
        record_event(actor, CatalogEvent.Action.CREATE, instance)
    return instance


def update_object(queryset, pk, serializer_class, data, actor):
    """Lock, validate, and save an existing catalog record alongside one UPDATE CatalogEvent."""
    with constraint_errors(), transaction.atomic():
        instance = get_object_or_404(queryset.select_for_update(), pk=pk)
        before = snapshot(instance)
        serializer = serializer_class(instance, data=data, partial=True)
        serializer.is_valid(raise_exception=True)
        instance = serializer.save()
        record_event(actor, CatalogEvent.Action.UPDATE, instance, before=before)
    return instance
