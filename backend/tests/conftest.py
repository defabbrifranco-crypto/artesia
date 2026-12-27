"""Fixtures condivise dalle prove del backend.

Ogni prova usa una cartella dei dati temporanea, un database nuovo e un client
HTTP che parla con l'applicazione reale (nessun servizio è simulato).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from artesia.app import create_app
from artesia.config import Settings
from artesia.routers import auth as auth_router

from . import helpers


def _build_app(settings: Settings):
    # il limitatore dei tentativi di accesso è un oggetto di modulo, condiviso fra le prove
    auth_router._limiter._failures.clear()
    return create_app(settings)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Impostazioni con una cartella dei dati vuota e senza interfaccia compilata."""
    return Settings(data_dir=tmp_path / "data", frontend_dist=tmp_path / "frontend-dist")


@pytest.fixture
def client(settings: Settings):
    app = _build_app(settings)
    with TestClient(app) as test_client:
        yield test_client
    app.state.engine.dispose()


@pytest.fixture
def make_client(tmp_path: Path) -> Callable:
    """Costruisce client aggiuntivi (per esempio su un'altra cartella dei dati)."""
    created = []

    def _make(frontend_dist: Path | None = None, data_dir: Path | None = None, **overrides):
        folder = data_dir or (tmp_path / f"custom-{len(created)}")
        app = _build_app(Settings(data_dir=folder, frontend_dist=frontend_dist, **overrides))
        created.append(app)
        return TestClient(app)

    yield _make
    for app in created:
        app.state.engine.dispose()


@pytest.fixture
def new_entity(client: TestClient) -> Callable:
    """Crea un'entità e ne restituisce la scheda; fallisce se la creazione non riesce."""

    def _new(kind: str, data: dict, tags: list[str] | None = None) -> dict:
        body: dict = {"kind": kind, "data": data}
        if tags is not None:
            body["tags"] = tags
        response = client.post("/api/entities", json=body)
        assert response.status_code == 201, response.text
        return response.json()

    return _new


@pytest.fixture
def jpeg() -> Callable:
    return helpers.jpeg_bytes


@pytest.fixture
def png() -> Callable:
    return helpers.png_bytes
