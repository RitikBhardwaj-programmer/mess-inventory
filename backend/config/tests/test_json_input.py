"""Odd JSON that a browser never sends: it gets 400 or 415, never a server error."""

import json
import re

import pytest
from rest_framework.exceptions import ValidationError

from accounts.models import User
from accounts.tests.helpers import CSRF, DOMAIN, LOGIN, PASSWORD, USERS, client_for, make_user
from catalog.models import Mess
from catalog.tests.helpers import ITEMS, make_item, make_vendor
from config.fields import IdField
from stock.tests.helpers import ISSUES, MOVEMENTS, RECEIPTS, WASTAGE, correction, entry, save

pytestmark = pytest.mark.django_db


def send(client, url, text, method="post", **extra):
    """Send `text` as it is: `1e999` is valid JSON, but Python cannot write it."""
    client.raise_request_exception = False
    return getattr(client, method)(url, data=text, content_type="application/json", **extra)


# --- Ids ---


@pytest.mark.parametrize(
    "value",
    [float("inf"), float("nan"), 3.9, 3.0, True, "3.9", "1e3", " 3", "-3", "٣", [3], {"id": 3}],
)
def test_an_id_is_an_integer_or_a_string_of_digits(value):
    with pytest.raises(ValidationError) as error:
        IdField(queryset=Mess.objects.all()).run_validation(value)

    # Not "does not exist": a row 3 must not make 3.9 valid.
    assert error.value.get_codes() == ["incorrect_type"]


def test_both_spellings_of_an_id_work_and_an_unknown_one_is_refused(mess_a):
    field = IdField(queryset=Mess.objects.all())

    assert field.run_validation(mess_a.pk) == mess_a
    assert field.run_validation(str(mess_a.pk)) == mess_a
    for unknown in (mess_a.pk + 1, -1, 10**30):
        with pytest.raises(ValidationError, match="does not exist"):
            field.run_validation(unknown)
    with pytest.raises(ValidationError):  # More digits than Python's int() reads.
        field.run_validation("9" * 5000)


@pytest.mark.parametrize(
    ("spelling", "refused"),
    # The first one shows that the requests are valid apart from the id.
    [("{}", False), ("1e999", True), ("{}.9", True)],
)
def test_every_endpoint_refuses_an_id_that_is_not_an_integer(
    admin_user, store_manager, mess_a, spelling, refused
):
    admin, store = client_for(admin_user), client_for(store_manager)
    rice, vendor = make_item("Rice"), make_vendor()

    def odd(pk):
        return f"<{pk}>"

    def request(client, url, body, method="post"):
        text = re.sub(r'"<(\d+)>"', lambda found: spelling.format(found[1]), json.dumps(body))
        return send(client, url, text, method)

    def correct(**replacement):
        [row] = save(store, RECEIPTS, {rice: 10}, vendor=vendor.pk)
        url = f"{MOVEMENTS}{row['id']}/correct/"
        return request(store, url, correction(replacement=replacement))

    save(store, RECEIPTS, {rice: 10}, vendor=vendor.pk)
    user = {"email": f"new@{DOMAIN}", "first_name": "New", "role": "MESS_MANAGER"}
    dal = {"name": "Dal", "unit": rice.unit_id, "category": odd(rice.category_id)}
    waste = [{"item": rice.pk, "quantity": "1", "reason": "rats"}]
    odd_row = [{"item": odd(rice.pk), "quantity": "1"}]
    answers = {
        "user mess": request(admin, USERS, {**user, "mess": odd(mess_a.pk)}),
        "item category": request(admin, ITEMS, dal),
        "item unit": request(admin, f"{ITEMS}{rice.pk}/", {"unit": odd(rice.unit_id)}, "patch"),
        "receipt vendor": request(store, RECEIPTS, entry({rice: 1}, vendor=odd(vendor.pk))),
        "receipt item": request(store, RECEIPTS, entry(odd_row, vendor=vendor.pk)),
        "issue mess": request(store, ISSUES, entry({rice: 1}, mess=odd(mess_a.pk))),
        "correct item": correct(item=odd(rice.pk)),
        "correct vendor": correct(vendor=odd(vendor.pk)),
    }
    # Last: the wastage needs stock at the mess, so only the odd id can be tried.
    if refused:
        # The new user above was refused, so Mess A has no manager yet.
        mess = client_for(make_user("mess.a", role=User.Role.MESS_MANAGER, mess=mess_a))
        answers["wastage mess"] = request(mess, WASTAGE, entry(waste, mess=odd(mess_a.pk)))

    codes = {name: answer.status_code for name, answer in answers.items()}
    assert all((code == 400) is refused and code < 500 for code in codes.values()), codes


# --- The body ---


@pytest.mark.parametrize("text", ["[" * 200_000, '{"email":' * 200_000], ids=["lists", "objects"])
def test_deeply_nested_json_is_400(api, admin_user, text):
    assert send(api, LOGIN, text, **CSRF).status_code == 400  # Without an account.
    response = send(client_for(admin_user), USERS, text)
    assert response.status_code == 400
    assert "nested" in response.json()["detail"]


def test_the_api_takes_json_only(api, admin_user):
    form = f"email={admin_user.email}&password={PASSWORD}"

    for content_type in ("application/x-www-form-urlencoded", "multipart/form-data; boundary=x"):
        assert api.post(LOGIN, form, content_type=content_type, **CSRF).status_code == 415
