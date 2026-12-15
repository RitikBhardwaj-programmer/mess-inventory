"""Shared factories and URL constants for catalog tests."""

from catalog.models import Category, Item, Unit, UnitKey, Vendor
from catalog.units import normalise_unit

UNITS = "/api/units/"
CATEGORIES = "/api/categories/"
ITEMS = "/api/items/"
MESSES = "/api/messes/"
VENDORS = "/api/vendors/"


def ensure_unit(code="kg", name="Kilogram", allows_decimal=True):
    """Return the unit with `code`, creating it and its UnitKeys if missing."""
    unit = Unit.objects.filter(code=code).first()
    if unit is None:
        unit = Unit.objects.create(code=code, name=name, allows_decimal=allows_decimal)
        for key in sorted({normalise_unit(code), normalise_unit(name)}):
            UnitKey.objects.create(key=key, unit=unit)
    return unit


def ensure_category(name="Grains"):
    """Return the category matching `name` ignoring case, creating it if missing."""
    category = Category.objects.filter(name__iexact=name).first()
    if category is None:
        category = Category.objects.create(name=name)
    return category


def make_unit(code="box", name="Box", allows_decimal=False):
    unit = Unit.objects.create(code=code, name=name, allows_decimal=allows_decimal)
    for key in sorted({normalise_unit(code), normalise_unit(name)}):
        UnitKey.objects.create(key=key, unit=unit)
    return unit


def make_category(name="Snacks"):
    return Category.objects.create(name=name)


def make_item(name="Basmati Rice", category=None, unit=None, **fields):
    if category is None:
        category = ensure_category("Grains")
    if unit is None:
        unit = ensure_unit("kg", "Kilogram", True)
    return Item.objects.create(name=name, category=category, unit=unit, **fields)


def make_vendor(name="Sharma Traders", **fields):
    return Vendor.objects.create(name=name, **fields)
