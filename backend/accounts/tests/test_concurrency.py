"""Requests at the same moment, each on its own database connection."""

from threading import Barrier, Thread

import pytest
from django.core.cache import cache
from django.db import connection
from rest_framework.test import APIClient

from accounts import services
from accounts.models import User
from accounts.tests.helpers import DOMAIN, USERS, bearer, login, make_user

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


def test_parallel_guesses_cannot_pass_the_login_limit():
    user = make_user("admin")

    responses = at_once(
        *[lambda: login(APIClient(), user.email, "wrong-password") for _ in range(10)]
    )

    codes = [response.status_code for response in responses]
    assert (codes.count(401), codes.count(429)) == (5, 5)
