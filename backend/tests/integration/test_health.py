from unittest.mock import patch

from sqlalchemy.exc import OperationalError


def test_health_ok(client) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_reports_database_failure(client) -> None:
    def broken_connect(*_args, **_kwargs):
        raise OperationalError("SELECT 1", {}, Exception("db down"))

    with patch("sqlalchemy.engine.Engine.connect", broken_connect):
        response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
