"""Stage 1 users must survive the move to roles. Uses the historical models, not today's."""

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

STAGE_1 = [("accounts", "0001_initial")]


def migrate(targets):
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    return MigrationExecutor(connection).loader.project_state(targets).apps


@pytest.mark.django_db(transaction=True)
def test_stage_1_users_get_a_role_or_are_deactivated():
    latest = MigrationExecutor(connection).loader.graph.leaf_nodes()
    try:
        old_user = migrate(STAGE_1).get_model("accounts", "User")
        old_user.objects.create(email="warden@nitsri.ac.in", is_superuser=True, is_staff=True)
        old_user.objects.create(email="a@nitsri.ac.in")
        old_user.objects.create(email="b@nitsri.ac.in")
    finally:
        new_user = migrate(latest).get_model("accounts", "User")

    rows = new_user.objects.order_by("id").values_list("email", "role", "is_active", "mess")
    assert list(rows) == [
        ("warden@nitsri.ac.in", "ADMIN", True, None),
        ("a@nitsri.ac.in", "STORE_MANAGER", False, None),
        ("b@nitsri.ac.in", "STORE_MANAGER", False, None),
    ]
