"""One logged-in API client per role, and a few items.

Balances are read through the Admin's client, so the tests check what a user sees.
"""

import pytest

from accounts.models import User
from accounts.tests.helpers import make_user
from catalog.tests.helpers import ensure_unit, make_item, make_vendor
from stock.tests.helpers import (
    ISSUES,
    RECEIPTS,
    STOCK,
    STORE_BALANCE,
    client_for,
    in_stock,
    mess_balance_url,
    post,
    save,
)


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
