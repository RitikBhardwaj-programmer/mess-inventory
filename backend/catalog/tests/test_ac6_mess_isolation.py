"""AC6: a Mess Manager sees only their own mess and gets 404 for another mess."""

import pytest

from accounts.tests.helpers import bearer
from catalog.tests.helpers import MESSES

pytestmark = pytest.mark.django_db


def test_ac6_mess_manager_sees_only_own_mess_and_gets_404_for_other(
    api, mess_manager, mess_a, mess_b
):
    bearer(api, mess_manager)

    listed = api.get(MESSES)
    assert listed.status_code == 200
    assert [row["id"] for row in listed.json()] == [mess_a.pk]

    assert api.get(f"{MESSES}{mess_a.pk}/").status_code == 200
    assert api.get(f"{MESSES}{mess_b.pk}/").status_code == 404


def test_ac6_mess_manager_cannot_modify_own_or_other_mess(api, mess_manager, mess_a, mess_b):
    bearer(api, mess_manager)

    own_res = api.patch(f"{MESSES}{mess_a.pk}/", {"name": "Changed"}, format="json")
    other_res = api.patch(f"{MESSES}{mess_b.pk}/", {"name": "Changed"}, format="json")
    assert own_res.status_code == 403
    assert other_res.status_code == 403
    mess_a.refresh_from_db()
    mess_b.refresh_from_db()
    assert mess_a.name == "Mess A"
    assert mess_b.name == "Mess B"


def test_ac6_admin_and_store_manager_see_all_messes(api, admin_user, store_manager, mess_a, mess_b):
    for user in (admin_user, store_manager):
        bearer(api, user)
        listed = api.get(MESSES)
        assert listed.status_code == 200
        assert [row["id"] for row in listed.json()] == [mess_a.pk, mess_b.pk]
        assert api.get(f"{MESSES}{mess_b.pk}/").status_code == 200
