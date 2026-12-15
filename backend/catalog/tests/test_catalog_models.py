"""Catalog models and database constraints by direct save."""

from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from catalog.models import CatalogEvent, Category, Item, Mess, Unit, UnitKey, Vendor
from catalog.tests.helpers import (
    ensure_category,
    ensure_unit,
    make_category,
    make_unit,
    make_vendor,
)

pytestmark = pytest.mark.django_db


def violated(constraint):
    return pytest.raises(IntegrityError, match=constraint)


# --- Database constraints by direct save ---


def test_db_unit_key_must_be_unique():
    u1 = Unit.objects.create(code="bx", name="Box", allows_decimal=False)
    u2 = Unit.objects.create(code="box", name="Boxes", allows_decimal=False)
    UnitKey.objects.create(key="box", unit=u1)

    with violated("catalog_unitkey_key_key"):
        UnitKey.objects.create(key="box", unit=u2)


def test_db_category_name_is_unique_ignoring_case():
    ensure_category("Grains")

    with violated("catalog_category_name_ci_unique"):
        Category.objects.create(name="  GRAINS  ")


def test_db_item_name_is_unique_ignoring_case():
    category = ensure_category("Grains")
    unit = ensure_unit("kg", "Kilogram", True)
    Item.objects.create(name="Basmati Rice", category=category, unit=unit)

    with violated("catalog_item_name_ci_unique"):
        Item.objects.create(name="  basmati   rice ", category=category, unit=unit)


def test_db_item_reorder_level_cannot_be_negative():
    category = ensure_category("Grains")
    unit = ensure_unit("kg", "Kilogram", True)

    Item.objects.create(name="Salt", category=category, unit=unit, reorder_level=None)
    Item.objects.create(name="Sugar", category=category, unit=unit, reorder_level=Decimal("0"))

    with violated("catalog_item_reorder_level_non_negative"):
        Item.objects.create(
            name="Flour", category=category, unit=unit, reorder_level=Decimal("-0.001")
        )


def test_db_mess_name_is_unique_ignoring_case():
    Mess.objects.create(name="Mess One", hostel_name="Hostel 1")

    with violated("catalog_mess_name_ci_unique"):
        Mess.objects.create(name="  mess   ONE ", hostel_name="Hostel 2")


def test_db_vendor_name_is_unique_ignoring_case():
    make_vendor("Kashmir Traders")

    with violated("catalog_vendor_name_ci_unique"):
        Vendor.objects.create(name="  KASHMIR   traders ")


def test_db_catalog_event_action_must_be_valid(admin_user):
    with violated("catalog_event_action_valid"):
        CatalogEvent.objects.create(
            actor=admin_user,
            action="INVALID",
            model_name="Item",
            object_id=1,
            object_label="Rice",
        )


def test_db_foreign_keys_use_protect(admin_user):
    category = make_category("Spices Test")
    unit = make_unit("jar", "Jar", False)
    item = Item.objects.create(name="Turmeric", category=category, unit=unit)
    CatalogEvent.objects.create(
        actor=admin_user,
        action=CatalogEvent.Action.CREATE,
        model_name="Item",
        object_id=item.pk,
        object_label=item.name,
        changes={},
    )

    with pytest.raises(ProtectedError), transaction.atomic():
        category.delete()
    with pytest.raises(ProtectedError), transaction.atomic():
        unit.delete()
    with pytest.raises(ProtectedError), transaction.atomic():
        admin_user.delete()


def test_direct_save_strips_and_collapses_whitespace():
    unit = Unit.objects.create(code="  tin  ", name="  Big   Tin  ")
    category = Category.objects.create(name="  Dry   Fruits  ")
    item = Item.objects.create(name="  Kashmiri   Almonds  ", category=category, unit=unit)
    mess = Mess.objects.create(name="  Indus   Mess ", hostel_name="  Indus   Hostel ")
    vendor = Vendor.objects.create(name="  Himalaya   Stores ", phone="  9876543210  ")

    assert (unit.code, unit.name) == ("tin", "Big Tin")
    assert category.name == "Dry Fruits"
    assert item.name == "Kashmiri Almonds"
    assert (mess.name, mess.hostel_name) == ("Indus Mess", "Indus Hostel")
    assert (vendor.name, vendor.phone) == ("Himalaya Stores", "9876543210")
