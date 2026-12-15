import pytest
from django.db import OperationalError, connection


@pytest.mark.django_db
def test_health_is_ok_without_login_when_the_database_answers(client):
    response = client.get("/api/health/")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_is_503_and_hides_the_reason_when_the_database_is_down(client, monkeypatch):
    def fail():
        raise OperationalError("connection to server at db-host failed")

    monkeypatch.setattr(connection, "cursor", fail)

    response = client.get("/api/health/")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}


def test_health_rejects_post(client):
    assert client.post("/api/health/").status_code == 405


def test_unknown_api_path_is_a_json_404(client, settings):
    settings.DEBUG = False

    response = client.get("/api/nope/")

    assert response.status_code == 404
    assert response.json() == {"detail": "Not found."}
