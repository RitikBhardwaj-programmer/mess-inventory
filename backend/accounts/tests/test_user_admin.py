"""The Admin's user management: create, edit, deactivate, activate, reset password."""

import logging

import pytest
from rest_framework.test import APIClient

from accounts.models import User
from accounts.tests.helpers import (
    DOMAIN,
    ME,
    NEW_PASSWORD,
    USERS,
    bearer,
    change_password,
    login,
    make_user,
    refresh,
    use_access_token,
)

pytestmark = pytest.mark.django_db

ADMIN = User.Role.ADMIN
STORE = User.Role.STORE_MANAGER
MESS = User.Role.MESS_MANAGER


@pytest.fixture
def admin_api(api, admin_user):
    bearer(api, admin_user)
    return api


def create(api, email="new", role="STORE_MANAGER", **fields):
    body = {"email": f"{email}@{DOMAIN}", "first_name": "Asha", "role": role, **fields}
    return api.post(USERS, body, format="json")


def edit(api, user, **fields):
    return api.patch(f"{USERS}{user.pk}/", fields, format="json")


def act(api, user, action):
    return api.post(f"{USERS}{user.pk}/{action}/")


# --- List and read ---


def test_list_filters_by_role_mess_and_status(admin_api, store_manager, mess_manager, mess_a):
    make_user("old", role=MESS, mess=mess_a, is_active=False)

    def emails(query):
        response = admin_api.get(USERS + query)
        assert response.status_code == 200
        return [row["email"].split("@")[0] for row in response.json()["results"]]

    assert emails("") == ["admin", "store", "mess.a", "old"]
    assert emails("?role=STORE_MANAGER") == ["store"]
    assert emails(f"?mess={mess_a.pk}") == ["mess.a", "old"]
    assert emails(f"?mess={mess_a.pk}&is_active=true") == ["mess.a"]


def test_read_one_user(admin_api, mess_manager, mess_a):
    body = admin_api.get(f"{USERS}{mess_manager.pk}/").json()

    assert (body["mess"], body["mess_name"]) == (mess_a.pk, "Mess A")
    assert admin_api.get(f"{USERS}999999/").status_code == 404


def test_there_is_no_delete(admin_api, store_manager):
    assert admin_api.delete(f"{USERS}{store_manager.pk}/").status_code == 405
    assert admin_api.delete(USERS).status_code == 405
    assert User.objects.filter(pk=store_manager.pk).exists()


# --- Create ---


def test_create_gives_a_temporary_password_once_and_it_must_be_changed(admin_api, mess_a):
    response = create(admin_api, role="MESS_MANAGER", mess=mess_a.pk)

    assert response.status_code == 201
    assert response["Cache-Control"] == "no-store"
    body = response.json()
    password = body["temporary_password"]
    assert len(password) == 19
    assert body["must_change_password"] is True
    assert (body["role"], body["mess"], body["is_active"]) == ("MESS_MANAGER", mess_a.pk, True)

    user = User.objects.get(pk=body["id"])
    assert user.check_password(password)
    assert password not in user.password
    assert "temporary_password" not in admin_api.get(f"{USERS}{user.pk}/").json()

    # The whole way in: log in, change the password, use the API.
    new_user = APIClient()
    bearer(new_user, user, password)
    changed = change_password(new_user, current=password)
    assert changed.status_code == 200
    use_access_token(new_user, changed.json()["access"])
    assert new_user.get(ME).json()["must_change_password"] is False
    assert login(APIClient(), user.email, password).status_code == 401
    assert login(APIClient(), user.email, NEW_PASSWORD).status_code == 200


def test_temporary_passwords_differ(admin_api, store_manager):
    passwords = {
        act(admin_api, store_manager, "reset-password").json()["temporary_password"]
        for _ in range(5)
    }

    assert len(passwords) == 5


@pytest.mark.parametrize(
    "email",
    [
        "asha@gmail.com",
        "asha@sub.nitsri.ac.in",
        "asha@nitsri.ac.in.evil.com",
        "asha@evilnitsri.ac.in",
        '"asha@nitsri.ac.in"@evil.com',
        "nitsri.ac.in",
        # PostgreSQL reads this letter as an S: the login for `store@` would find two accounts.
        "\u017ftore@nitsri.ac.in",
    ],
)
def test_only_the_college_domain_is_accepted(admin_api, email):
    response = create(admin_api, email="x")
    assert response.status_code == 201
    body = {"email": email, "first_name": "Asha", "role": "ADMIN"}

    response = admin_api.post(USERS, body, format="json")

    assert response.status_code == 400
    assert "email" in response.json()


def test_the_domain_comes_from_settings(admin_api, settings):
    settings.ALLOWED_EMAIL_DOMAIN = "example.edu"

    assert create(admin_api).status_code == 400
    body = {"email": "asha@EXAMPLE.edu", "first_name": "Asha", "role": "ADMIN"}
    assert admin_api.post(USERS, body, format="json").status_code == 201


@pytest.mark.parametrize("email", ["store", "STORE"])
def test_an_email_can_be_used_once_in_any_letter_case(admin_api, store_manager, email):
    response = create(admin_api, email=email, role="ADMIN")

    assert response.status_code == 400
    assert "email" in response.json()


@pytest.mark.parametrize("missing", ["email", "first_name", "role"])
def test_create_needs_email_name_and_role(admin_api, missing):
    body = {"email": f"x@{DOMAIN}", "first_name": "Asha", "role": "ADMIN"}
    del body[missing]

    response = admin_api.post(USERS, body, format="json")

    assert response.status_code == 400
    assert missing in response.json()


def test_create_ignores_privileged_fields(admin_api):
    response = create(
        admin_api,
        is_superuser=True,
        is_staff=True,
        must_change_password=False,
        password="chosen-by-the-client",
        session_version=7,
    )

    assert response.status_code == 201
    user = User.objects.get(pk=response.json()["id"])
    assert (user.is_superuser, user.is_staff, user.session_version) == (False, False, 0)
    assert user.must_change_password
    assert not user.check_password("chosen-by-the-client")


# --- The role rules through the API (the database rules are in test_user_model.py) ---


def test_api_rejects_a_second_active_store_manager(admin_api, store_manager):
    response = create(admin_api)

    assert response.status_code == 400
    assert "active Store Manager" in response.json()["role"][0]
    assert User.objects.filter(role=STORE).count() == 1


def test_api_rejects_a_second_active_manager_for_a_mess(admin_api, mess_manager, mess_a):
    response = create(admin_api, role="MESS_MANAGER", mess=mess_a.pk)

    assert response.status_code == 400
    assert "active Mess Manager" in response.json()["mess"][0]


def test_api_rejects_a_mess_manager_without_a_mess(admin_api):
    for fields in ({}, {"mess": None}):
        response = create(admin_api, role="MESS_MANAGER", **fields)
        assert response.status_code == 400
        assert "mess" in response.json()


@pytest.mark.parametrize("role", ["ADMIN", "STORE_MANAGER"])
def test_api_rejects_a_mess_on_any_other_role(admin_api, mess_a, role):
    response = create(admin_api, role=role, mess=mess_a.pk)

    assert response.status_code == 400
    assert "mess" in response.json()


def test_api_rejects_an_unknown_role_and_an_unknown_or_inactive_mess(admin_api, mess_a):
    assert "role" in create(admin_api, role="SUPERUSER").json()
    assert "mess" in create(admin_api, role="MESS_MANAGER", mess=999999).json()

    mess_a.is_active = False
    mess_a.save()
    assert "mess" in create(admin_api, role="MESS_MANAGER", mess=mess_a.pk).json()


def test_replacing_the_store_manager_keeps_the_old_account(admin_api, store_manager):
    assert act(admin_api, store_manager, "deactivate").json()["is_active"] is False

    assert create(admin_api).status_code == 201

    store_manager.refresh_from_db()
    assert (store_manager.first_name, store_manager.role) == ("Test", STORE)
    response = act(admin_api, store_manager, "activate")
    assert response.status_code == 400
    assert "role" in response.json()
    store_manager.refresh_from_db()
    assert not store_manager.is_active


def test_replacing_a_mess_manager_keeps_the_old_account(admin_api, mess_manager, mess_a):
    act(admin_api, mess_manager, "deactivate")

    assert create(admin_api, role="MESS_MANAGER", mess=mess_a.pk).status_code == 201

    mess_manager.refresh_from_db()
    assert mess_manager.mess == mess_a
    response = act(admin_api, mess_manager, "activate")
    assert response.status_code == 400
    assert "mess" in response.json()


# --- Edit ---


def test_edit_changes_name_role_and_mess(admin_api, mess_manager, mess_b):
    response = edit(admin_api, mess_manager, first_name="Ravi", mess=mess_b.pk)
    assert response.status_code == 200
    assert (response.json()["first_name"], response.json()["mess_name"]) == ("Ravi", "Mess B")

    response = edit(admin_api, mess_manager, role="STORE_MANAGER", mess=None)
    assert response.status_code == 200
    assert (response.json()["role"], response.json()["mess"]) == ("STORE_MANAGER", None)


def test_edit_keeps_the_role_rules(admin_api, store_manager, mess_manager, mess_a, mess_b):
    other = make_user("mess.b", role=MESS, mess=mess_b)

    assert "role" in edit(admin_api, other, role="STORE_MANAGER", mess=None).json()
    assert "mess" in edit(admin_api, other, mess=mess_a.pk).json()
    assert "mess" in edit(admin_api, other, mess=None).json()
    assert "mess" in edit(admin_api, other, role="ADMIN").json()
    assert "mess" in edit(admin_api, store_manager, role="MESS_MANAGER").json()
    other.refresh_from_db()
    assert (other.role, other.mess) == (MESS, mess_b)


def test_a_former_manager_can_be_edited_while_the_new_one_is_active(
    admin_api, mess_manager, mess_a
):
    old = make_user("old", role=MESS, mess=mess_a, is_active=False)

    assert edit(admin_api, old, last_name="Bhat", mess=mess_a.pk).status_code == 200


def test_edit_cannot_escalate_or_touch_other_fields(admin_api, store_manager):
    before = User.objects.filter(pk=store_manager.pk).values().get()

    response = edit(
        admin_api,
        store_manager,
        id=999,
        email=f"other@{DOMAIN}",
        password="chosen-by-the-client",
        is_superuser=True,
        is_staff=True,
        is_active=False,
        must_change_password=True,
        session_version=0,
        groups=[1],
    )

    assert response.status_code == 200
    assert User.objects.filter(pk=store_manager.pk).values().get() == before


def test_put_is_not_allowed(admin_api, store_manager):
    assert admin_api.put(f"{USERS}{store_manager.pk}/", {}, format="json").status_code == 405


def test_managers_cannot_promote_themselves(api, store_manager, mess_manager, mess_a):
    for user in (store_manager, mess_manager):
        bearer(api, user)
        assert edit(api, user, role="ADMIN", mess=None).status_code == 403
        assert create(api, email="friend", role="ADMIN").status_code == 403
    assert not User.objects.filter(role=ADMIN).exists()


def test_a_role_change_applies_to_tokens_that_already_exist(api, admin_user):
    second = make_user("admin2")
    other = APIClient()
    bearer(other, second)
    assert other.get(USERS).status_code == 200
    bearer(api, admin_user)

    assert edit(api, second, role="STORE_MANAGER").status_code == 200

    assert other.get(USERS).status_code == 403


# --- The last active Admin ---


def test_the_last_active_admin_cannot_be_deactivated_or_lose_the_role(admin_api, admin_user):
    make_user("former.admin", is_active=False)

    response = act(admin_api, admin_user, "deactivate")
    assert response.status_code == 400
    assert "last active Admin" in response.json()["detail"]
    response = edit(admin_api, admin_user, role="STORE_MANAGER")
    assert response.status_code == 400
    assert "last active Admin" in response.json()["role"][0]

    admin_user.refresh_from_db()
    assert (admin_user.is_active, admin_user.role) == (True, ADMIN)
    # Other edits of the last Admin are fine, also with the role repeated.
    assert edit(admin_api, admin_user, role="ADMIN", first_name="Warden").status_code == 200


def test_an_admin_can_leave_when_another_one_is_active(admin_api, admin_user):
    second = User.objects.create_superuser(f"second@{DOMAIN}", "x", first_name="Second")

    assert edit(admin_api, second, role="STORE_MANAGER").status_code == 200
    second.refresh_from_db()
    assert (second.is_superuser, second.is_staff) == (False, False)

    assert edit(admin_api, second, role="ADMIN").status_code == 200
    assert act(admin_api, admin_user, "deactivate").status_code == 200
    assert admin_api.get(ME).status_code == 401


# --- Reset password ---


def test_reset_password_replaces_the_old_one(admin_api, store_manager):
    response = act(admin_api, store_manager, "reset-password")

    assert response.status_code == 200
    assert response["Cache-Control"] == "no-store"
    assert response.json()["must_change_password"] is True
    assert login(APIClient(), store_manager.email).status_code == 401
    password = response.json()["temporary_password"]
    assert login(APIClient(), store_manager.email, password).status_code == 200


def test_reset_password_does_not_activate_an_account(admin_api):
    gone = make_user("gone", role=STORE, is_active=False)

    password = act(admin_api, gone, "reset-password").json()["temporary_password"]

    assert login(APIClient(), gone.email, password).status_code == 401


def test_an_admin_cannot_reset_their_own_password_without_knowing_it(admin_api, admin_user):
    assert act(admin_api, admin_user, "reset-password").status_code == 400


@pytest.mark.parametrize("action", ["deactivate", "activate", "reset-password"])
def test_actions_on_an_unknown_user_are_404(admin_api, action):
    assert admin_api.post(f"{USERS}999999/{action}/").status_code == 404


# --- Nothing leaks ---


def test_no_response_or_log_shows_a_password_hash_or_a_password(api, admin_user, caplog):
    caplog.set_level(logging.DEBUG)
    answers = [bearer(api, admin_user), refresh(api), api.get(ME), api.get(USERS)]
    created = create(api)
    user = User.objects.get(pk=created.json()["id"])
    reset = act(api, user, "reset-password")
    temporary = [created.json()["temporary_password"], reset.json()["temporary_password"]]
    answers += [
        created,
        reset,
        create(api),
        api.get(f"{USERS}{user.pk}/"),
        edit(api, user, last_name="Dar"),
        act(api, user, "deactivate"),
        act(api, user, "activate"),
        login(APIClient(), user.email, "wrong-password"),
        login(APIClient(), user.email, temporary[1]),
        change_password(api, current="wrong-password"),
        change_password(api),
    ]
    hashes = User.objects.values_list("password", flat=True)

    for response in answers:
        text = response.content.decode()
        assert "md5$" not in text
        assert not any(hashed in text for hashed in hashes)
        assert '"password"' not in text
        assert "session_version" not in text
        shown = [password for password in temporary if password in text]
        assert len(shown) == (response in (created, reset))
    for secret in [*hashes, *temporary, "md5$", NEW_PASSWORD, "wrong-password"]:
        assert secret not in caplog.text
