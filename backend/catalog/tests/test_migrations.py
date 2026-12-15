"""Tests for catalog data migrations."""

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from catalog.models import Category, Item, Unit, UnitKey

pytestmark = pytest.mark.django_db(transaction=True)


def test_default_units_and_categories_exist_after_migration():
    executor = MigrationExecutor(connection)
    leaf_targets = executor.loader.graph.leaf_nodes()

    executor.migrate([("catalog", "0002_catalog_models")])
    Item.objects.all().delete()
    Unit.objects.all().delete()
    Category.objects.all().delete()
    MigrationExecutor(connection).migrate(leaf_targets)

    units = {unit.code: unit for unit in Unit.objects.all()}
    assert set(units) == {"kg", "g", "L", "mL", "pcs", "dozen", "packet"}
    for code in ("kg", "g", "L", "mL"):
        assert units[code].allows_decimal is True
    for code in ("pcs", "dozen", "packet"):
        assert units[code].allows_decimal is False

    assert set(UnitKey.objects.values_list("key", flat=True)) == {
        "kg",
        "g",
        "l",
        "ml",
        "pcs",
        "dozen",
        "packet",
    }
    assert set(Category.objects.values_list("name", flat=True)) == {
        "Grains",
        "Pulses",
        "Dairy",
        "Vegetables",
        "Fruits",
        "Spices",
        "Oil",
        "Other",
    }
