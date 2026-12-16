"""Migration 0003 changes the trigger function of 0002 and can be taken back."""

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

pytestmark = pytest.mark.django_db(transaction=True)


def guard():
    with connection.cursor() as cursor:
        cursor.execute("SELECT prosrc FROM pg_proc WHERE proname = 'stock_movement_guard'")
        [[source]] = cursor.fetchall()
    return source


def migrate(targets):
    MigrationExecutor(connection).migrate(targets)


def test_the_accepted_replacement_rule_can_be_taken_back():
    latest = MigrationExecutor(connection).loader.graph.leaf_nodes()
    new = guard()
    try:
        migrate([("stock", "0001_initial")])
        migrate([("stock", "0002_append_only")])
        original = guard()
        migrate([("stock", "0003_accepted_replacement")])
        assert guard() == new != original
        migrate([("stock", "0002_append_only")])
        assert guard() == original
    finally:
        migrate(latest)
    assert guard() == new
