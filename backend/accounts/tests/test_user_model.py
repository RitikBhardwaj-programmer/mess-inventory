import pytest
from django.contrib.auth import authenticate
from django.db import IntegrityError

from accounts.models import User

PASSWORD = "throwaway-Pass-123"


def test_email_is_the_login_and_there_is_no_username():
    assert User.USERNAME_FIELD == "email"
    assert "username" not in [field.name for field in User._meta.get_fields()]


@pytest.mark.django_db
def test_create_user_hashes_the_password_and_gives_no_admin_rights():
    user = User.objects.create_user("store@nitsri.ac.in", PASSWORD)

    assert user.password != PASSWORD
    assert user.check_password(PASSWORD)
    assert not user.is_staff
    assert not user.is_superuser


def test_create_user_needs_an_email():
    with pytest.raises(ValueError):
        User.objects.create_user("", PASSWORD)


@pytest.mark.django_db
def test_create_superuser_gets_admin_rights():
    user = User.objects.create_superuser("admin@nitsri.ac.in", PASSWORD)

    assert user.is_staff
    assert user.is_superuser


@pytest.mark.django_db
def test_login_ignores_email_letter_case():
    user = User.objects.create_user("Store@nitsri.ac.in", PASSWORD)

    assert authenticate(email="store@NITSRI.ac.in", password=PASSWORD) == user


@pytest.mark.django_db
def test_two_emails_that_differ_only_in_case_are_rejected():
    User.objects.create_user("store@nitsri.ac.in", PASSWORD)

    with pytest.raises(IntegrityError):
        User.objects.create_user("STORE@nitsri.ac.in", PASSWORD)
