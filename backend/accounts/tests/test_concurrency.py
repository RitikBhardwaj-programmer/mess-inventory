"""Requests at the same moment, each on its own database connection."""

from threading import Barrier, Thread

import pytest
from django.core.cache import cache
from django.db import connection
from rest_framework.test import APIClient

from accounts import services
from accounts.models import User
from accounts.tests.helpers import (
    DOMAIN,
    USERS,
    bearer,
    client_for,
    codes,
    login,
    make_mess,
    make_user,
)
from catalog import services as catalog_services
from catalog.tests.helpers import MESSES

# Real commits: the threads must see each other's rows.
pytestmark = pytest.mark.django_db(transaction=True)

STORE = User.Role.STORE_MANAGER


@pytest.fixture(autouse=True)
def _clean_cache():
    # The table flush after a transactional test covers models only, not the cache table.
    cache.clear()
    yield
    cache.clear()


def at_once(*calls):
    """Run the calls in parallel and return their results in order."""
    barrier = Barrier(len(calls))
    results = [None] * len(calls)

    def run(index, call):
        try:
            barrier.wait(timeout=10)
            results[index] = call()
        except Exception as exc:  # noqa: BLE001 - shown by the assertion in the test.
            results[index] = exc
        finally:
            connection.close()

    threads = [Thread(target=run, args=item) for item in enumerate(calls)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    return results


def test_two_requests_cannot_both_create_an_active_store_manager():
    clients = []
    for name in ("admin1", "admin2"):
        client = APIClient()
        bearer(client, make_user(name))
        clients.append(client)

    def create(client, email):
        body = {"email": f"{email}@{DOMAIN}", "first_name": "New", "role": "STORE_MANAGER"}
        return client.post(USERS, body, format="json")

    responses = at_once(lambda: create(clients[0], "s1"), lambda: create(clients[1], "s2"))

    assert sorted(response.status_code for response in responses) == [201, 400]
    [refused] = [response for response in responses if response.status_code == 400]
    assert "active Store Manager" in refused.json()["role"][0]
    assert User.objects.filter(role=STORE, is_active=True).count() == 1


def test_the_second_of_two_open_transactions_waits_and_then_fails(monkeypatch):
    # The test above can also pass if one request simply ends first. Here both inserts are
    # held until both transactions are open, so neither could see the other's row.
    both_open = Barrier(2)
    real_create = User.objects.create_user

    def create_together(*args, **kwargs):
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM accounts_user WHERE role = 'STORE_MANAGER'")
            assert cursor.fetchone() == (0,)
        both_open.wait(timeout=10)
        return real_create(*args, **kwargs)

    monkeypatch.setattr(User.objects, "create_user", create_together)

    def create(email):
        services.create_user({"email": f"{email}@{DOMAIN}", "role": STORE})
        return "created"

    results = at_once(lambda: create("s1"), lambda: create("s2"))

    assert results.count("created") == 1
    [error] = [result for result in results if result != "created"]
    assert isinstance(error, services.ValidationError), repr(error)
    assert User.objects.filter(role=STORE).count() == 1


def test_two_admins_cannot_deactivate_each_other_at_once():
    for _ in range(5):
        User.objects.all().delete()
        first, second = make_user("admin1"), make_user("admin2")

        at_once(
            lambda a=second: services.set_active(a.pk, False),
            lambda b=first: services.set_active(b.pk, False),
        )

        assert User.objects.filter(is_active=True).count() == 1


def test_the_second_admin_to_leave_waits_and_is_refused(overlap):
    first, second = make_user("admin1"), make_user("admin2")

    results = overlap(
        services,
        "lock_user",
        lambda: services.set_active(first.pk, False),
        lambda: services.set_active(second.pk, False),
    )

    assert isinstance(results[0], User), results
    assert isinstance(results[1], services.ValidationError), results
    assert list(User.objects.filter(is_active=True)) == [second]


# --- A Mess Manager gets a mess while another Admin edits that mess ---
#
# The edit holds the mess and needs the row of its Admin for the audit event at commit. The other
# request holds the rows of the Admins and needs the mess.


@pytest.fixture
def edit_mess_b(mess_b):
    client = client_for(make_user("admin1"))
    return lambda **fields: client.patch(f"{MESSES}{mess_b.pk}/", fields, format="json")


def _activate(client, mess):
    manager = make_user("mess.b", role=User.Role.MESS_MANAGER, mess=mess, is_active=False)
    return lambda: client.post(f"{USERS}{manager.pk}/activate/")


def _create(client, mess):
    body = {"email": f"mess.b@{DOMAIN}", "first_name": "New", "role": "MESS_MANAGER"}
    return lambda: client.post(USERS, {**body, "mess": mess.pk}, format="json")


def _move(client, mess):
    manager = make_user("mess.a", role=User.Role.MESS_MANAGER, mess=make_mess("Mess A"))
    return lambda: client.patch(f"{USERS}{manager.pk}/", {"mess": mess.pk}, format="json")


@pytest.fixture(params=[_activate, _create, _move])
def give_mess_b_a_manager(request, mess_b):
    """(the request, its status code when it succeeds)"""
    call = request.param(client_for(make_user("admin2")), mess_b)
    return call, 201 if request.param is _create else 200


def active_managers(mess):
    return User.objects.filter(mess=mess, is_active=True).count()


def test_a_manager_gets_a_mess_that_is_edited_at_the_same_moment(
    overlap, edit_mess_b, give_mess_b_a_manager, mess_b
):
    call, success = give_mess_b_a_manager

    results = overlap(
        catalog_services, "record_event", lambda: edit_mess_b(hostel_name="New Hostel"), call
    )

    assert codes(results) == [200, success]
    assert active_managers(mess_b) == 1


def test_a_manager_cannot_get_a_mess_that_is_switched_off_at_the_same_moment(
    overlap, edit_mess_b, give_mess_b_a_manager, mess_b
):
    call, _ = give_mess_b_a_manager

    results = overlap(catalog_services, "record_event", lambda: edit_mess_b(is_active=False), call)

    assert codes(results) == [200, 400]
    assert results[1].json() == {"mess": [services.INACTIVE_MESS]}
    assert active_managers(mess_b) == 0


def test_a_mess_that_gets_a_manager_at_the_same_moment_cannot_be_switched_off(
    overlap, edit_mess_b, give_mess_b_a_manager, mess_b
):
    call, success = give_mess_b_a_manager

    results = overlap(services, "require_active_mess", call, lambda: edit_mess_b(is_active=False))

    assert codes(results) == [success, 400]
    mess_b.refresh_from_db()
    assert (mess_b.is_active, active_managers(mess_b)) == (True, 1)


def test_parallel_guesses_cannot_pass_the_login_limit():
    user = make_user("admin")

    responses = at_once(
        *[lambda: login(APIClient(), user.email, "wrong-password") for _ in range(10)]
    )

    codes = [response.status_code for response in responses]
    assert (codes.count(401), codes.count(429)) == (5, 5)
