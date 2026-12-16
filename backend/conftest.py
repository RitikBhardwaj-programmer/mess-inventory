"""Fixtures shared by every app's tests."""

import time
from threading import Event, Thread, get_ident

import pytest
from django.db import connection
from rest_framework.test import APIClient

from accounts.models import User
from accounts.tests.helpers import DOMAIN, client_for, make_mess, make_user
from catalog.tests.helpers import ensure_unit, make_item, make_vendor
from stock.tests.helpers import (
    ISSUES,
    RECEIPTS,
    STOCK,
    STORE_BALANCE,
    in_stock,
    mess_balance_url,
    post,
    save,
)


@pytest.fixture(autouse=True)
def _auth_settings(settings):
    # Tests do not depend on the developer's .env values.
    settings.ALLOWED_EMAIL_DOMAIN = DOMAIN
    settings.NUM_PROXIES = 0
    # Faster hashing; the hasher is not what these tests check.
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def mess_a(db):
    return make_mess("Mess A")


@pytest.fixture
def mess_b(db):
    return make_mess("Mess B")


@pytest.fixture
def admin_user(db):
    return make_user("admin", role=User.Role.ADMIN)


@pytest.fixture
def store_manager(db):
    return make_user("store", role=User.Role.STORE_MANAGER)


@pytest.fixture
def mess_manager(mess_a):
    return make_user("mess.a", role=User.Role.MESS_MANAGER, mess=mess_a)


@pytest.fixture
def admin(admin_user):
    return client_for(admin_user)


@pytest.fixture
def store(store_manager):
    return client_for(store_manager)


@pytest.fixture
def mess(mess_manager):
    """The Mess Manager of Mess A."""
    return client_for(mess_manager)


@pytest.fixture
def other_manager(mess_b):
    return make_user("mess.b", role=User.Role.MESS_MANAGER, mess=mess_b)


@pytest.fixture
def other_mess(other_manager):
    """The Mess Manager of Mess B."""
    return client_for(other_manager)


@pytest.fixture
def vendor(db):
    return make_vendor("Sharma Traders")


@pytest.fixture
def rice(db):
    return make_item("Rice")


@pytest.fixture
def dal(db):
    return make_item("Dal")


@pytest.fixture
def eggs(db):
    """Counted in pieces: whole numbers only."""
    return make_item("Eggs", unit=ensure_unit("pcs", "Pieces", False))


@pytest.fixture
def receive(store, vendor):
    """receive({rice: 100}) puts stock in the store."""
    return lambda rows, **fields: save(store, RECEIPTS, rows, vendor=vendor.pk, **fields)


@pytest.fixture
def send(store):
    """send(mess_a, {rice: 10}) makes a pending issue."""
    return lambda to, rows, **fields: save(store, ISSUES, rows, mess=to.pk, **fields)


@pytest.fixture
def stock_mess(receive, send, mess_a, mess):
    """stock_mess({rice: 10}) puts stock in Mess A, through the store."""

    def put(rows):
        receive(rows)
        issues = send(mess_a, rows)
        for row in issues:
            post(mess, f"{STOCK}issues/{row['id']}/accept/", expect=200)
        return issues

    return put


@pytest.fixture
def disputed(receive, send, mess_a, mess, rice):
    """100 kg rice received, 60 kg issued to Mess A, and the mess disputes it."""
    receive({rice: 100})
    [row] = send(mess_a, {rice: 60})
    url = f"{STOCK}issues/{row['id']}/"
    post(mess, f"{url}dispute/", {"note": "received 50 kg, not 60 kg"}, expect=200)
    return url


@pytest.fixture
def store_stock(admin):
    return lambda: in_stock(admin, STORE_BALANCE)


@pytest.fixture
def mess_stock(admin, mess_a):
    return lambda mess=mess_a: in_stock(admin, mess_balance_url(mess))


def _somebody_waits_for_a_lock():
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM pg_locks WHERE NOT granted")
            if cursor.fetchone()[0]:
                return True
        time.sleep(0.02)
    return False


@pytest.fixture
def overlap(monkeypatch):
    """overlap(module, name, first, second) runs both calls and returns their results.

    `first` stops inside its transaction, right after it called `module.name`. Then `second`
    starts. `first` goes on when `second` waits for a lock, so `second` decides on the old data
    if the lock is missing or in the wrong place. (Two parallel requests without this can pass
    a test because one simply ends first.) The test needs `django_db(transaction=True)`.
    """

    def run(module, name, first, second):
        inside, waited, owner = Event(), [], []
        real = getattr(module, name)

        def pause(*args, **kwargs):
            result = real(*args, **kwargs)
            if get_ident() in owner and not inside.is_set():
                inside.set()
                waited.append(_somebody_waits_for_a_lock())
            return result

        monkeypatch.setattr(module, name, pause)
        results = [None, None]

        def call(index, function):
            try:
                if index == 0:
                    owner.append(get_ident())
                else:
                    if not inside.wait(timeout=10):
                        raise TimeoutError("The first call never reached the pause.")
                results[index] = function()
            except Exception as exc:  # noqa: BLE001 - shown by the assertion in the test.
                results[index] = exc
            finally:
                connection.close()

        threads = [Thread(target=call, args=item) for item in enumerate((first, second))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)
        if waited != [True]:
            pytest.fail(f"The second call did not wait for a lock: {results}")
        return results

    return run
