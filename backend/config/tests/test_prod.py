"""Production settings, SPA serving, WhiteNoise assets and deploy checks."""

import json
import os
import subprocess
import sys

import pytest
from django.conf import settings as django_settings
from django.test import override_settings

from accounts.tests.helpers import DOMAIN

# --- SPA and API routing ---


@pytest.fixture
def dist(tmp_path, settings):
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app-abc123.js").write_text("console.log(1)")
    (tmp_path / "index.html").write_text('<div id="root"></div>')
    settings.FRONTEND_DIST = tmp_path
    return tmp_path


@pytest.mark.parametrize(
    "path",
    ["/", "/admin/reports/issues", "/store/receipts/new", "/mess", "/login"],
)
def test_page_urls_return_index_html_with_no_cache(client, dist, path):
    response = client.get(path)

    assert response.status_code == 200
    assert response.content == b'<div id="root"></div>'
    assert response["Cache-Control"] == "no-cache"


@pytest.mark.parametrize(
    "path",
    ["/api/nope/", "/api/nope", "/api/", "/api/stock/movements/nope/"],
)
def test_unknown_api_paths_are_a_json_404(client, dist, settings, path):
    settings.DEBUG = False
    response = client.get(path)

    assert response.status_code == 404
    assert response["Content-Type"] == "application/json"


def test_missing_slash_on_an_api_path_still_redirects(client, dist):
    response = client.get("/api/health")

    assert (response.status_code, response["Location"]) == (301, "/api/health/")


def test_pages_are_read_only(client, dist):
    assert client.post("/admin/reports/issues").status_code == 405


def test_without_a_build_there_are_no_pages(client, settings, tmp_path):
    settings.FRONTEND_DIST = tmp_path / "missing"

    assert client.get("/admin/reports/issues").status_code == 404


def test_whitenoise_serves_the_built_assets(client, dist):
    middleware = [*django_settings.MIDDLEWARE]
    middleware.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
    with override_settings(MIDDLEWARE=middleware, WHITENOISE_ROOT=dist):
        response = client.get("/assets/app-abc123.js")
        content = b"".join(response.streaming_content)

    assert response.status_code == 200
    assert content == b"console.log(1)"


# --- config.settings.prod (child process because prod.py edits MIDDLEWARE) ---

RENDER_ENV = {
    "DJANGO_SETTINGS_MODULE": "config.settings.prod",
    "DJANGO_SECRET_KEY": "test-only-" + "abcdefghij" * 6,
    "POSTGRES_DB": "x",
    "POSTGRES_USER": "x",
    "POSTGRES_PASSWORD": "x",
    "ALLOWED_EMAIL_DOMAIN": DOMAIN,
    "RENDER_EXTERNAL_HOSTNAME": "mess-inventory.onrender.com",
    "RENDER_EXTERNAL_URL": "https://mess-inventory.onrender.com",
    "DJANGO_ALLOWED_HOSTS": "",
    "NUM_PROXIES": "3",
}


def run_prod(*args, env_overrides=None, check=True):
    env = {**os.environ, **RENDER_ENV, **(env_overrides or {})}
    result = subprocess.run(  # noqa: S603
        [sys.executable, *args],
        cwd=django_settings.BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if check:
        assert result.returncode == 0, result.stderr
    return result


def test_prod_settings_on_render():
    names = [
        "ALLOWED_HOSTS",
        "CSRF_TRUSTED_ORIGINS",
        "NUM_PROXIES",
        "SECURE_PROXY_SSL_HEADER",
        "SECURE_SSL_REDIRECT",
        "SECURE_HSTS_SECONDS",
        "SECURE_HSTS_PRELOAD",
        "SECURE_HSTS_INCLUDE_SUBDOMAINS",
    ]
    script = (
        "import json, django; django.setup()\n"
        "from django.conf import settings\n"
        f"data = {{name: getattr(settings, name) for name in {names!r}}}\n"
        "data['DB_OPTIONS'] = settings.DATABASES['default']['OPTIONS']\n"
        "print(json.dumps(data))"
    )

    values = json.loads(run_prod("-c", script, env_overrides={"POSTGRES_SSLMODE": ""}).stdout)
    assert values["ALLOWED_HOSTS"] == ["mess-inventory.onrender.com"]
    assert values["CSRF_TRUSTED_ORIGINS"] == ["https://mess-inventory.onrender.com"]
    assert values["NUM_PROXIES"] == 3
    assert values["SECURE_PROXY_SSL_HEADER"] == ["HTTP_X_FORWARDED_PROTO", "https"]
    assert values["SECURE_SSL_REDIRECT"] is True
    assert values["SECURE_HSTS_SECONDS"] == 3600
    assert values["SECURE_HSTS_PRELOAD"] is False
    assert values["SECURE_HSTS_INCLUDE_SUBDOMAINS"] is False
    assert values["DB_OPTIONS"] == {"connect_timeout": 10}

    ssl_values = json.loads(
        run_prod("-c", script, env_overrides={"POSTGRES_SSLMODE": "require"}).stdout
    )
    assert ssl_values["DB_OPTIONS"] == {"connect_timeout": 10, "sslmode": "require"}


def test_prod_requires_allowed_hosts():
    result = run_prod(
        "-c",
        "import django; django.setup()",
        env_overrides={"DJANGO_ALLOWED_HOSTS": "", "RENDER_EXTERNAL_HOSTNAME": ""},
        check=False,
    )
    assert result.returncode != 0
    assert "ImproperlyConfigured" in result.stderr


def test_check_deploy_has_only_the_two_intended_hsts_warnings():
    result = run_prod("manage.py", "check", "--deploy")

    found = {word.strip("?()") for word in result.stderr.split() if word.startswith("(security.")}
    assert found == {"security.W005", "security.W021"}
