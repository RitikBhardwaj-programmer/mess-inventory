"""AC1, filtering, ordering, deactivation rules, and audit log tests for catalog."""

from decimal import Decimal

import pytest

from accounts.models import User
from accounts.tests.helpers import bearer, make_mess
from catalog.models import CatalogEvent, Category, Item, Mess, Unit, UnitKey
from catalog.tests.helpers import (
    CATEGORIES,
    ITEMS,
    MESSES,
    UNITS,
    VENDORS,
    ensure_category,
    ensure_unit,
    make_item,
    make_unit,
    make_vendor,
)

pytestmark = pytest.mark.django_db


# --- AC1: roles, units, items, duplicate checks, audit log ---


def test_ac1_admin_creates_and_edits_category_and_item(api, admin_user):
    unit = ensure_unit("kg", "Kilogram", True)
    bearer(api, admin_user)

    cat_res = api.post(CATEGORIES, {"name": "  Frozen   Foods "}, format="json")
    assert cat_res.status_code == 201
    cat_id = cat_res.json()["id"]
    assert cat_res.json()["name"] == "Frozen Foods"

    cat_patch = api.patch(f"{CATEGORIES}{cat_id}/", {"name": "Frozen"}, format="json")
    assert cat_patch.status_code == 200
    assert cat_patch.json()["name"] == "Frozen"

    item_res = api.post(
        ITEMS,
        {"name": "  Full   Cream   Milk ", "category": cat_id, "unit": unit.pk},
        format="json",
    )
    assert item_res.status_code == 201
    item_data = item_res.json()
    assert item_data["name"] == "Full Cream Milk"
    assert item_data["category_name"] == "Frozen"
    assert item_data["unit_code"] == "kg"
    assert item_data["allows_decimal"] is True
    assert item_data["is_active"] is True

    item_patch = api.patch(
        f"{ITEMS}{item_data['id']}/",
        {"name": "Toned Milk", "reorder_level": "12.500"},
        format="json",
    )
    assert item_patch.status_code == 200
    assert item_patch.json()["name"] == "Toned Milk"
    assert item_patch.json()["reorder_level"] == "12.500"

    events = list(
        CatalogEvent.objects.filter(model_name="Item", object_id=item_data["id"]).order_by("id")
    )
    assert len(events) == 2
    assert (events[0].actor, events[0].action) == (admin_user, CatalogEvent.Action.CREATE)
    assert (events[1].actor, events[1].action) == (admin_user, CatalogEvent.Action.UPDATE)
    assert events[1].changes == {
        "name": ["Full Cream Milk", "Toned Milk"],
        "reorder_level": [None, "12.500"],
    }


def test_ac1_store_manager_cannot_create_or_edit_items_or_categories(api, store_manager):
    unit = ensure_unit("kg", "Kilogram", True)
    category = ensure_category("Grains")
    item = make_item("Wheat", category=category, unit=unit)
    bearer(api, store_manager)

    assert api.post(CATEGORIES, {"name": "Snacks"}, format="json").status_code == 403
    patch_cat = api.patch(f"{CATEGORIES}{category.pk}/", {"name": "X"}, format="json")
    assert patch_cat.status_code == 403
    new_item = {"name": "Basmati Rice", "category": category.pk, "unit": unit.pk}
    assert api.post(ITEMS, new_item, format="json").status_code == 403
    patch_item = api.patch(f"{ITEMS}{item.pk}/", {"reorder_level": "25.000"}, format="json")
    assert patch_item.status_code == 403
    assert CatalogEvent.objects.count() == 0


def test_ac1_admin_creates_and_edits_items(api, admin_user):
    unit = ensure_unit("kg", "Kilogram", True)
    category = ensure_category("Grains")
    bearer(api, admin_user)

    created = api.post(
        ITEMS,
        {"name": "Basmati Rice", "category": category.pk, "unit": unit.pk},
        format="json",
    )
    assert created.status_code == 201
    item_id = created.json()["id"]

    edited = api.patch(f"{ITEMS}{item_id}/", {"reorder_level": "25.000"}, format="json")
    assert edited.status_code == 200

    events = list(CatalogEvent.objects.filter(model_name="Item", object_id=item_id).order_by("id"))
    assert [(e.actor_id, e.action) for e in events] == [
        (admin_user.pk, CatalogEvent.Action.CREATE),
        (admin_user.pk, CatalogEvent.Action.UPDATE),
    ]


def test_ac1_admin_creates_edits_and_deletes_unit(api, admin_user):
    bearer(api, admin_user)

    created = api.post(
        UNITS,
        {"code": "bx", "name": "Box", "allows_decimal": False},
        format="json",
    )
    assert created.status_code == 201
    unit_id = created.json()["id"]
    assert sorted(UnitKey.objects.filter(unit_id=unit_id).values_list("key", flat=True)) == [
        "box",
        "bx",
    ]

    # Can edit both code and name, ignoring own keys.
    edited = api.patch(
        f"{UNITS}{unit_id}/",
        {"code": "box", "name": "Boxes", "allows_decimal": True},
        format="json",
    )
    assert edited.status_code == 200
    assert edited.json()["code"] == "box"
    assert edited.json()["name"] == "Boxes"
    assert edited.json()["allows_decimal"] is True
    assert list(UnitKey.objects.filter(unit_id=unit_id).values_list("key", flat=True)) == ["box"]

    deleted = api.delete(f"{UNITS}{unit_id}/")
    assert deleted.status_code == 204
    assert not Unit.objects.filter(pk=unit_id).exists()
    assert not UnitKey.objects.filter(unit_id=unit_id).exists()

    delete_event = CatalogEvent.objects.order_by("-id").first()
    assert delete_event.actor == admin_user
    assert delete_event.action == CatalogEvent.Action.DELETE
    assert delete_event.model_name == "Unit"
    assert delete_event.object_id == unit_id
    assert delete_event.object_label == "box"


def test_ac1_store_and_mess_manager_cannot_create_edit_or_delete_units(
    api, store_manager, mess_manager
):
    unit = ensure_unit("kg", "Kilogram", True)
    for user in (store_manager, mess_manager):
        bearer(api, user)
        assert api.post(UNITS, {"code": "tin", "name": "Tin"}, format="json").status_code == 403
        assert api.patch(f"{UNITS}{unit.pk}/", {"name": "Kilo"}, format="json").status_code == 403
        assert api.delete(f"{UNITS}{unit.pk}/").status_code == 403
    assert CatalogEvent.objects.count() == 0


@pytest.mark.parametrize("variant", ["Kgs", "kilogram", "K.G.", "kilograms", "kilo", "  k . g .  "])
def test_ac1_duplicate_unit_rejected_when_kg_exists(api, admin_user, variant):
    ensure_unit("kg", "Kilogram", True)
    bearer(api, admin_user)

    by_code = api.post(
        UNITS, {"code": variant, "name": "Weight", "allows_decimal": True}, format="json"
    )
    assert by_code.status_code == 400
    assert by_code.json()["code"] == ["Same as existing unit: kg"]

    by_name = api.post(
        UNITS, {"code": "wt", "name": variant, "allows_decimal": True}, format="json"
    )
    assert by_name.status_code == 400
    assert by_name.json()["name"] == ["Same as existing unit: kg"]

    assert Unit.objects.filter(code=variant).count() == 0
    assert CatalogEvent.objects.count() == 0


def test_ac1_unit_code_matching_another_units_name_rejected_on_create_and_edit(api, admin_user):
    ensure_unit("kg", "Kilogram", True)
    make_unit("bx", "Box", False)
    tin = make_unit("tin", "Tin", False)
    bearer(api, admin_user)

    create_conflict = api.post(
        UNITS, {"code": "Boxes", "name": "Crate", "allows_decimal": False}, format="json"
    )
    assert create_conflict.status_code == 400
    assert create_conflict.json()["code"] == ["Same as existing unit: bx"]

    edit_conflict = api.patch(f"{UNITS}{tin.pk}/", {"code": "K.G."}, format="json")
    assert edit_conflict.status_code == 400
    assert edit_conflict.json()["code"] == ["Same as existing unit: kg"]

    edit_name_conflict = api.patch(f"{UNITS}{tin.pk}/", {"name": "Box"}, format="json")
    assert edit_name_conflict.status_code == 400
    assert edit_name_conflict.json()["name"] == ["Same as existing unit: bx"]

    tin.refresh_from_db()
    assert (tin.code, tin.name) == ("tin", "Tin")
    assert CatalogEvent.objects.count() == 0


@pytest.mark.parametrize("bad", ["", "   ", "...", "s", " . "])
def test_ac1_unit_normalising_to_nothing_is_rejected(api, admin_user, bad):
    unit = make_unit("tin", "Tin", False)
    bearer(api, admin_user)

    assert api.post(UNITS, {"code": bad, "name": "Crate"}, format="json").status_code == 400
    assert api.post(UNITS, {"code": "crt", "name": bad}, format="json").status_code == 400
    assert api.patch(f"{UNITS}{unit.pk}/", {"code": bad}, format="json").status_code == 400
    assert CatalogEvent.objects.count() == 0


def test_a_unit_whose_normalised_key_is_too_long_is_rejected(api, admin_user):
    """Lower case turns U+0130 into two characters, so a name that fits can have a key that does
    not fit."""
    unit = make_unit("tin", "Tin", False)
    bearer(api, admin_user)
    long_name = "\u0130" * 60

    created = api.post(UNITS, {"code": "crt", "name": long_name}, format="json")
    edited = api.patch(f"{UNITS}{unit.pk}/", {"name": long_name}, format="json")

    assert (created.status_code, edited.status_code) == (400, 400)
    assert list(created.json()) == list(edited.json()) == ["name"]
    assert CatalogEvent.objects.count() == 0


def test_ac1_unit_used_by_item_cannot_be_deleted(api, admin_user):
    unit = ensure_unit("kg", "Kilogram", True)
    category = ensure_category("Grains")
    make_item("Wheat", category=category, unit=unit)
    bearer(api, admin_user)

    response = api.delete(f"{UNITS}{unit.pk}/")

    assert response.status_code == 400
    assert "used by an item" in response.json()["detail"]
    assert Unit.objects.filter(pk=unit.pk).exists()
    assert CatalogEvent.objects.count() == 0


def test_ac1_duplicate_item_name_any_case_rejected(api, admin_user):
    unit = ensure_unit("kg", "Kilogram", True)
    category = ensure_category("Grains")
    make_item("Basmati Rice", category=category, unit=unit)
    other = make_item("Moong Dal", category=category, unit=unit)

    bearer(api, admin_user)
    for duplicate in ("basmati rice", "BASMATI RICE", "  Basmati   Rice  "):
        res = api.post(
            ITEMS,
            {"name": duplicate, "category": category.pk, "unit": unit.pk},
            format="json",
        )
        assert res.status_code == 400
        assert "name" in res.json()

        patch_res = api.patch(f"{ITEMS}{other.pk}/", {"name": duplicate}, format="json")
        assert patch_res.status_code == 400
        assert "name" in patch_res.json()

    assert Item.objects.count() == 2
    assert CatalogEvent.objects.count() == 0


# --- Uniqueness, filters, ordering, deactivation, audit log ---


def test_duplicate_category_mess_and_vendor_names_rejected_ignoring_case(api, admin_user):
    ensure_category("Grains")
    make_mess("Mess Alpha")
    make_vendor("Sharma Traders")
    bearer(api, admin_user)

    cat_res = api.post(CATEGORIES, {"name": "  grains  "}, format="json")
    assert cat_res.status_code == 400
    assert "name" in cat_res.json()

    mess_res = api.post(MESSES, {"name": "MESS   ALPHA", "hostel_name": "Hostel 1"}, format="json")
    assert mess_res.status_code == 400
    assert "name" in mess_res.json()

    vendor_res = api.post(VENDORS, {"name": "sharma   traders"}, format="json")
    assert vendor_res.status_code == 400
    assert "name" in vendor_res.json()

    assert CatalogEvent.objects.count() == 0


def test_list_endpoints_have_no_pagination_and_correct_ordering_and_filters(api, admin_user):
    # Start empty: the default units and categories may or may not be there.
    Unit.objects.all().delete()
    Category.objects.all().delete()
    kg = ensure_unit("kg", "Kilogram", True)
    box = make_unit("box", "Box", False)
    grains = ensure_category("Grains")
    dairy = ensure_category("Dairy")
    make_item("Milk", category=dairy, unit=kg, is_active=True)
    make_item("Atta", category=grains, unit=kg, is_active=False)
    make_item("Cheese", category=dairy, unit=box, is_active=True)
    make_mess("Mess B")
    Mess.objects.create(name="Mess A", hostel_name="Hostel A", is_active=False)
    make_vendor("Zeta Foods", is_active=False)
    make_vendor("Alpha Traders", is_active=True)
    bearer(api, admin_user)

    units = api.get(UNITS).json()
    assert isinstance(units, list)
    assert [row["code"] for row in units] == ["box", "kg"]

    categories = api.get(CATEGORIES).json()
    assert [row["name"] for row in categories] == ["Dairy", "Grains"]

    items = api.get(ITEMS).json()
    assert [row["name"] for row in items] == ["Atta", "Cheese", "Milk"]
    assert items[0]["category_name"] == "Grains"
    assert items[0]["unit_code"] == "kg"
    assert items[0]["allows_decimal"] is True
    assert items[1]["allows_decimal"] is False

    assert [row["name"] for row in api.get(f"{ITEMS}?is_active=true").json()] == ["Cheese", "Milk"]
    assert [row["name"] for row in api.get(f"{ITEMS}?is_active=false").json()] == ["Atta"]
    assert [row["name"] for row in api.get(f"{ITEMS}?category={dairy.pk}").json()] == [
        "Cheese",
        "Milk",
    ]
    assert [row["name"] for row in api.get(f"{ITEMS}?unit={box.pk}").json()] == ["Cheese"]

    assert [row["name"] for row in api.get(MESSES).json()] == ["Mess A", "Mess B"]
    assert [row["name"] for row in api.get(f"{MESSES}?is_active=true").json()] == ["Mess B"]

    assert [row["name"] for row in api.get(VENDORS).json()] == ["Alpha Traders", "Zeta Foods"]
    assert [row["name"] for row in api.get(f"{VENDORS}?is_active=false").json()] == ["Zeta Foods"]


def test_mess_cannot_be_deactivated_with_active_mess_manager(api, admin_user, mess_a, mess_manager):
    bearer(api, admin_user)

    blocked = api.patch(f"{MESSES}{mess_a.pk}/", {"is_active": False}, format="json")
    assert blocked.status_code == 400
    assert blocked.json()["is_active"] == ["Deactivate its Mess Manager first."]
    mess_a.refresh_from_db()
    assert mess_a.is_active is True
    assert CatalogEvent.objects.count() == 0

    User.objects.filter(pk=mess_manager.pk).update(is_active=False)
    allowed = api.patch(f"{MESSES}{mess_a.pk}/", {"is_active": False}, format="json")
    assert allowed.status_code == 200
    assert allowed.json()["is_active"] is False
    assert CatalogEvent.objects.count() == 1


def test_items_messes_and_vendors_are_switched_off_with_is_active(api, admin_user):
    unit = ensure_unit("kg", "Kilogram", True)
    category = ensure_category("Grains")
    item = make_item("Sugar", category=category, unit=unit)
    mess = make_mess("Mess North")
    vendor = make_vendor("Chinar Supplies", phone="9876543210")
    bearer(api, admin_user)

    assert (
        api.patch(f"{ITEMS}{item.pk}/", {"is_active": False}, format="json").json()["is_active"]
        is False
    )
    assert (
        api.patch(f"{MESSES}{mess.pk}/", {"is_active": False}, format="json").json()["is_active"]
        is False
    )
    assert (
        api.patch(f"{VENDORS}{vendor.pk}/", {"is_active": False}, format="json").json()["is_active"]
        is False
    )

    assert CatalogEvent.objects.count() == 3


def test_item_negative_reorder_level_rejected_and_zero_allowed(api, admin_user):
    unit = ensure_unit("kg", "Kilogram", True)
    category = ensure_category("Grains")
    bearer(api, admin_user)

    bad = api.post(
        ITEMS,
        {"name": "Salt", "category": category.pk, "unit": unit.pk, "reorder_level": "-0.001"},
        format="json",
    )
    assert bad.status_code == 400
    assert "reorder_level" in bad.json()

    good = api.post(
        ITEMS,
        {"name": "Salt", "category": category.pk, "unit": unit.pk, "reorder_level": "0"},
        format="json",
    )
    assert good.status_code == 201
    assert Decimal(good.json()["reorder_level"]) == Decimal("0")
    assert CatalogEvent.objects.count() == 1


def test_audit_log_records_one_event_per_write_and_none_on_failed_write(
    api, admin_user, store_manager
):
    category = ensure_category("Pulses")
    unit = ensure_unit("kg", "Kilogram", True)
    # Failed writes (403 and 400) create zero events.
    bearer(api, store_manager)
    assert api.post(UNITS, {"code": "tin", "name": "Tin"}, format="json").status_code == 403
    bearer(api, admin_user)
    assert api.post(VENDORS, {"name": "   "}, format="json").status_code == 400
    assert CatalogEvent.objects.count() == 0

    vendor_res = api.post(
        VENDORS, {"name": "  Jhelum   Traders ", "phone": " 9900112233 "}, format="json"
    )
    assert vendor_res.status_code == 201
    vendor_id = vendor_res.json()["id"]

    vendor_patch = api.patch(f"{VENDORS}{vendor_id}/", {"phone": ""}, format="json")
    assert vendor_patch.status_code == 200

    item_res = api.post(
        ITEMS,
        {
            "name": "Rajma",
            "category": category.pk,
            "unit": unit.pk,
            "reorder_level": "15.250",
        },
        format="json",
    )
    assert item_res.status_code == 201

    events = list(CatalogEvent.objects.order_by("id"))
    assert len(events) == 3
    assert (events[0].actor, events[0].action, events[0].model_name, events[0].object_label) == (
        admin_user,
        CatalogEvent.Action.CREATE,
        "Vendor",
        "Jhelum Traders",
    )
    assert events[0].changes == {
        "name": [None, "Jhelum Traders"],
        "phone": [None, "9900112233"],
        "is_active": [None, True],
    }
    assert (events[1].actor, events[1].action, events[1].changes) == (
        admin_user,
        CatalogEvent.Action.UPDATE,
        {"phone": ["9900112233", ""]},
    )
    assert (events[2].actor, events[2].action, events[2].model_name) == (
        admin_user,
        CatalogEvent.Action.CREATE,
        "Item",
    )
    assert events[2].changes == {
        "name": [None, "Rajma"],
        "category": [None, category.pk],
        "unit": [None, unit.pk],
        "reorder_level": [None, "15.250"],
        "is_active": [None, True],
    }


def test_mess_manager_cannot_be_reactivated_on_an_inactive_mess(
    api, admin_user, mess_a, mess_manager
):
    bearer(api, admin_user)
    assert api.post(f"/api/users/{mess_manager.pk}/deactivate/").status_code == 200
    off = api.patch(f"{MESSES}{mess_a.pk}/", {"is_active": False}, format="json")
    assert off.status_code == 200

    refused = api.post(f"/api/users/{mess_manager.pk}/activate/")

    assert refused.status_code == 400
    assert refused.json()["mess"] == ["This mess is inactive. Activate the mess first."]
    mess_manager.refresh_from_db()
    assert mess_manager.is_active is False
