"""What the login limit stands on: the shared cache and the client address behind a proxy."""

import pytest
from django.conf import settings as django_settings
from django.core.cache import cache
from django.test import RequestFactory

from accounts.auth import client_ip
from accounts.tests.helpers import CSRF, DOMAIN, LOGIN, login


def test_the_default_cache_is_shared_between_processes():
    assert django_settings.CACHES["default"]["BACKEND"] == "config.cache.AtomicDatabaseCache"


@pytest.mark.django_db
def test_incr_of_a_missing_or_expired_key_raises():
    with pytest.raises(ValueError):
        cache.incr("nothing")
    cache.set("gone", 1, timeout=-1)
    with pytest.raises(ValueError):
        cache.incr("gone")


@pytest.mark.parametrize(
    ("hops", "forwarded_for", "expected"),
    [
        (0, "203.0.113.9", "10.0.0.1"),
        (1, "198.51.100.7", "198.51.100.7"),
        (1, "1.2.3.4, 198.51.100.7", "198.51.100.7"),
        (1, "", "10.0.0.1"),
        (1, "198.51.100.7, ", "10.0.0.1"),
        (2, "1.2.3.4, 198.51.100.7, 10.9.9.9", "198.51.100.7"),
        (2, "198.51.100.7", "10.0.0.1"),
    ],
)
def test_client_ip_takes_the_nth_address_from_the_right(settings, hops, forwarded_for, expected):
    settings.NUM_PROXIES = hops
    request = RequestFactory().get("/", REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR=forwarded_for)

    assert client_ip(request) == expected


@pytest.mark.django_db
def test_a_fake_forwarded_for_header_does_not_avoid_the_login_limit(api):
    body = {"email": f"nobody@{DOMAIN}", "password": "wrong-password"}
    for i in range(5):
        api.post(LOGIN, body, format="json", HTTP_X_FORWARDED_FOR=f"203.0.113.{i}", **CSRF)

    assert login(api, body["email"]).status_code == 429
