"""The user model, its database constraints (spec section 4) and `createsuperuser`."""

from io import StringIO

import pytest
from django.contrib.auth import authenticate
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from accounts.models import User
from accounts.tests.helpers import DOMAIN, ME, PASSWORD, USERS, bearer, make_mess, make_user

ADMIN = User.Role.ADMIN
STORE = User.Role.STORE_MANAGER
MESS = User.Role.MESS_MANAGER


def test_email_is_the_login_and_there_is_no_username():
    assert User.USERNAME_FIELD == "email"
    assert "username" not in [field.name for field in User._meta.get_fields()]


@pytest.mark.django_db
def test_create_user_hashes_the_password_and_gives_no_admin_rights():
    user = User.objects.create_user("store@nitsri.ac.in", PASSWORD, role=STORE)

    assert user.password != PASSWORD
    assert user.check_password(PASSWORD)
    assert not user.is_staff
    assert not user.is_superuser


def test_create_user_needs_an_email():
    with pytest.raises(ValueError):
        User.objects.create_user("", PASSWORD, role=STORE)


@pytest.mark.django_db
def test_login_ignores_email_letter_case():
    user = User.objects.create_user("Store@nitsri.ac.in", PASSWORD, role=STORE)

    assert authenticate(email="store@NITSRI.ac.in", password=PASSWORD) == user


# --- Constraints, by direct save (no API, no serializer) ---


def violated(constraint):
    """The save must fail on exactly this database constraint."""
    return pytest.raises(IntegrityError, match=constraint)


@pytest.mark.django_db
def test_two_emails_that_differ_only_in_case_are_rejected():
    make_user("admin")

    with violated("accounts_user_email_ci_unique"):
        make_user("ADMIN")


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["", "admin", "STUDENT"])
def test_db_rejects_an_unknown_role(role):
    with violated("accounts_user_role_valid"):
        make_user("x", role=role)


@pytest.mark.django_db
def test_db_rejects_a_mess_manager_without_a_mess():
    with violated("accounts_user_mess_matches_role"):
        make_user("x", role=MESS)


@pytest.mark.django_db
@pytest.mark.parametrize("role", [ADMIN, STORE])
def test_db_rejects_a_mess_on_any_other_role(role, mess_a):
    with violated("accounts_user_mess_matches_role"):
        make_user("x", role=role, mess=mess_a)


@pytest.mark.django_db
def test_db_allows_only_one_active_store_manager(store_manager):
    with violated("accounts_user_one_active_store_manager"), transaction.atomic():
        make_user("store2", role=STORE)
    second = make_user("store2", role=STORE, is_active=False)

    second.is_active = True
    with violated("accounts_user_one_active_store_manager"), transaction.atomic():
        second.save()

    User.objects.filter(pk=store_manager.pk).update(is_active=False)
    second.save()
    assert User.objects.get(role=STORE, is_active=True) == second


@pytest.mark.django_db
def test_db_allows_only_one_active_manager_per_mess(mess_manager, mess_a, mess_b):
    with violated("accounts_user_one_active_manager_per_mess"), transaction.atomic():
        make_user("a2", role=MESS, mess=mess_a)

    # Another mess, and any number of former managers, are fine.
    make_user("b", role=MESS, mess=mess_b)
    make_user("old1", role=MESS, mess=mess_a, is_active=False)
    make_user("old2", role=MESS, mess=mess_a, is_active=False)


@pytest.mark.django_db
def test_several_admins_can_be_active():
    make_user("admin1")
    make_user("admin2")


@pytest.mark.django_db
def test_a_mess_with_a_manager_cannot_be_deleted(mess_manager, mess_a):
    with pytest.raises(ProtectedError):
        mess_a.delete()
    make_mess("No manager").delete()


# --- createsuperuser: the first Admin ---


def createsuperuser(monkeypatch, email):
    monkeypatch.setenv("DJANGO_SUPERUSER_PASSWORD", PASSWORD)
    call_command("createsuperuser", interactive=False, email=email, stdout=StringIO())


@pytest.mark.django_db
def test_createsuperuser_makes_an_admin_who_can_use_the_api(monkeypatch, api):
    createsuperuser(monkeypatch, f"warden@{DOMAIN}")

    user = User.objects.get()
    assert (user.role, user.mess, user.must_change_password) == (ADMIN, None, False)
    bearer(api, user)
    assert api.get(ME).json()["role"] == "ADMIN"
    assert api.get(USERS).status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize("email", ["warden@gmail.com", f"mes\u017f@{DOMAIN}"])
def test_createsuperuser_refuses_another_email_domain_and_lookalike_letters(monkeypatch, email):
    with pytest.raises(CommandError, match="college email"):
        createsuperuser(monkeypatch, email)

    assert not User.objects.exists()


def test_a_superuser_cannot_have_another_role():
    with pytest.raises(ValueError):
        User.objects.create_superuser(f"x@{DOMAIN}", PASSWORD, role=STORE)
