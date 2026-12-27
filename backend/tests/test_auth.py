"""Prove dell'accesso con password."""

from __future__ import annotations

from .helpers import assert_error

PASSWORD = "segreta-123"


def _login(client, password: str):
    return client.post("/api/auth/login", json={"password": password})


def test_password_protects_the_api(client):
    assert client.get("/api/auth/state").json()["required"] is False
    assert client.post("/api/auth/password", json={"new_password": PASSWORD}).status_code == 200
    # chi ha impostato la password resta collegato
    assert client.get("/api/entities").status_code == 200

    wrong_change = {"current_password": "sbagliata", "new_password": "altra"}
    assert_error(client.post("/api/auth/password", json=wrong_change), 401, "invalid_password")

    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/entities").status_code == 401
    assert_error(_login(client, "sbagliata"), 401, "invalid_password")
    assert _login(client, PASSWORD).status_code == 200
    assert client.get("/api/entities").status_code == 200


def test_too_many_wrong_passwords_are_blocked(client):
    client.post("/api/auth/password", json={"new_password": PASSWORD})
    client.post("/api/auth/logout")
    for _ in range(5):
        assert_error(_login(client, "sbagliata"), 401, "invalid_password")
    # anche la password giusta resta bloccata fino allo scadere dell'attesa
    assert_error(_login(client, PASSWORD), 429, "too_many_attempts")
