from tests.conftest import TEST_PASSWORD


def test_protected_endpoints_require_login(client) -> None:
    for path in ("/api/v1/auth/me", "/api/v1/jobs"):
        response = client.get(path)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_login_me_logout(client, user) -> None:
    response = client.post(
        "/api/v1/auth/login", json={"username": "owner", "password": TEST_PASSWORD}
    )
    assert response.status_code == 200
    cookie = response.headers["set-cookie"]
    assert "plaai_session=" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie

    assert client.get("/api/v1/auth/me").json() == {"username": "owner"}

    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401


def test_wrong_password_is_rejected(client, user) -> None:
    response = client.post("/api/v1/auth/login", json={"username": "owner", "password": "nope"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_sixth_failed_attempt_is_rate_limited(client, user) -> None:
    for _ in range(5):
        assert (
            client.post(
                "/api/v1/auth/login", json={"username": "owner", "password": "nope"}
            ).status_code
            == 401
        )
    response = client.post(
        "/api/v1/auth/login", json={"username": "owner", "password": TEST_PASSWORD}
    )
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "TOO_MANY_REQUESTS"


def test_tampered_cookie_is_rejected(client, user) -> None:
    client.cookies.set("plaai_session", "forged.token.value")
    assert client.get("/api/v1/auth/me").status_code == 401


def test_validation_errors_use_common_format(client) -> None:
    response = client.post("/api/v1/auth/login", json={"username": ""})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
