"""Tests for the `manage.py seed_demo` command."""

import io
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from accounts.models import User
from catalog.models import Item, Mess, Vendor
from stock import services
from stock.models import StockMovement

pytestmark = pytest.mark.django_db

VALID_PASSWORDS = {
    "DEMO_ADMIN_PASSWORD": "Demo-Admin-Pass-2026!",
    "DEMO_STORE_PASSWORD": "Demo-Store-Pass-2026!",
    "DEMO_MESS_PASSWORD": "Demo-Mess-Pass-2026!",
}


def _set_demo_env(monkeypatch, *, demo_data="true", **overrides):
    monkeypatch.setenv("DEMO_DATA", demo_data)
    for key, val in {**VALID_PASSWORDS, **overrides}.items():
        if val is None:
            monkeypatch.delenv(key, raising=False)
        else:
            monkeypatch.setenv(key, val)


def test_seed_demo_refuses_without_demo_data_flag(monkeypatch):
    _set_demo_env(monkeypatch, demo_data="false")
    with pytest.raises(CommandError, match="DEMO_DATA=true"):
        call_command("seed_demo")
    assert StockMovement.objects.count() == 0


def test_seed_demo_refuses_missing_or_weak_password_without_printing_it(monkeypatch):
    weak = "password123"
    _set_demo_env(monkeypatch, DEMO_ADMIN_PASSWORD=weak)
    with pytest.raises(CommandError) as exc:
        call_command("seed_demo")
    assert weak not in str(exc.value)

    _set_demo_env(monkeypatch, DEMO_STORE_PASSWORD=None)
    with pytest.raises(CommandError, match="DEMO_STORE_PASSWORD"):
        call_command("seed_demo")


def test_seed_demo_refuses_if_active_store_manager_exists(monkeypatch, store_manager):
    _set_demo_env(monkeypatch)
    with pytest.raises(CommandError, match="Store Manager"):
        call_command("seed_demo")
    assert StockMovement.objects.count() == 0


def test_seed_demo_refuses_if_demo_admin_email_exists(monkeypatch):
    from accounts.tests.helpers import make_user

    make_user("demo.admin", role=User.Role.ADMIN)
    _set_demo_env(monkeypatch)
    with pytest.raises(CommandError, match="Demo user accounts"):
        call_command("seed_demo")
    assert StockMovement.objects.count() == 0


def test_seed_demo_seeds_expected_features_is_idempotent_and_non_negative(monkeypatch):
    _set_demo_env(monkeypatch)
    out = io.StringIO()
    call_command("seed_demo", stdout=out)
    assert "Seeded demo data." in out.getvalue()

    assert Mess.objects.count() == 10
    assert Vendor.objects.count() == 4
    assert Item.objects.count() >= 25
    assert User.objects.filter(role=User.Role.ADMIN).count() == 1
    assert User.objects.filter(role=User.Role.STORE_MANAGER).count() == 1
    assert User.objects.filter(role=User.Role.MESS_MANAGER).count() == 10
    assert User.objects.filter(must_change_password=True).count() == 0

    # Required stock features.
    assert (
        StockMovement.objects.filter(
            type=StockMovement.Type.ISSUE, status=StockMovement.Status.PENDING
        ).count()
        == 2
    )
    assert (
        StockMovement.objects.filter(
            type=StockMovement.Type.ISSUE, status=StockMovement.Status.DISPUTED
        ).count()
        == 1
    )
    assert (
        StockMovement.objects.filter(
            type=StockMovement.Type.RETURN, status=StockMovement.Status.PENDING
        ).count()
        == 1
    )
    assert StockMovement.objects.filter(disputed_issue__isnull=False).exists()
    assert StockMovement.objects.filter(type=StockMovement.Type.WASTE, mess__isnull=True).exists()
    assert StockMovement.objects.filter(type=StockMovement.Type.WASTE, mess__isnull=False).exists()
    assert StockMovement.objects.filter(type=StockMovement.Type.REVERSAL).count() >= 1

    # At least 2 low-stock items at store, and no negative balance anywhere.
    store_balances = services.balances(services.STORE)
    low_count = 0
    for item in Item.objects.all():
        bal = store_balances.get(item.pk, Decimal("0"))
        assert bal >= 0
        if item.is_active and item.reorder_level is not None and bal <= item.reorder_level:
            low_count += 1
    assert low_count >= 2

    yesterday = services.today() - timedelta(days=1)
    consumed_messes = set(
        StockMovement.objects.filter(
            type=StockMovement.Type.CONSUME, date=yesterday, reversal__isnull=True
        ).values_list("mess_id", flat=True)
    )
    assert len(consumed_messes) < Mess.objects.filter(is_active=True).count()

    for mess in Mess.objects.all():
        mess_balances = services.balances(mess)
        for qty in mess_balances.values():
            assert qty >= 0

    cutoff = services.today() - timedelta(days=3)
    for row in StockMovement.objects.filter(date__lt=cutoff).select_related("created_by"):
        assert row.created_by.role == User.Role.ADMIN
        assert row.note != ""

    # Second run prints "Demo data exists" and changes nothing.
    count_before = StockMovement.objects.count()
    out2 = io.StringIO()
    call_command("seed_demo", stdout=out2)
    assert out2.getvalue().strip() == "Demo data exists"
    assert StockMovement.objects.count() == count_before
