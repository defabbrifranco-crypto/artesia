"""Prove di backup e ripristino."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import pytest

from .helpers import assert_error, upload_photo


def _names(client) -> set[str]:
    return {item["name"] for item in client.get("/api/entities").json()["items"]}


def _backup_then_change(client, new_entity, jpeg) -> tuple[str, dict]:
    """Opera con foto, backup, poi modifiche che il ripristino deve annullare."""
    work = new_entity("artwork", {"name": "Prima del backup"})
    photo = upload_photo(client, jpeg(), entity_id=work["id"]).json()
    response = client.post("/api/system/backup")
    assert response.status_code == 201, response.text
    assert response.json()["photos"] == 1  # una immagine, anche se i suoi file sono tre
    new_entity("artwork", {"name": "Dopo il backup"})
    assert client.delete(f"/api/photos/{photo['id']}").status_code == 204
    return response.json()["name"], photo


def test_restore_brings_back_data_and_photos(client, new_entity, jpeg):
    name, photo = _backup_then_change(client, new_entity, jpeg)

    response = client.post(f"/api/system/backups/{name}/restore")
    assert response.status_code == 200, response.text
    assert _names(client) == {"Prima del backup"}
    assert client.get(f"/api/photos/{photo['id']}/image").status_code == 200
    # prima di sostituire i dati viene salvata una copia dello stato corrente
    saved = {item["name"] for item in client.get("/api/system/backups").json()["items"]}
    assert response.json()["safety_backup"] in saved


def test_restore_from_uploaded_file(client, new_entity, jpeg):
    name, _photo = _backup_then_change(client, new_entity, jpeg)
    content = client.get(f"/api/system/backups/{name}").content

    response = client.post("/api/system/restore", files={"file": (name, content, "application/zip")})
    assert response.status_code == 200, response.text
    assert _names(client) == {"Prima del backup"}


def test_failed_restore_leaves_data_untouched(client, new_entity, jpeg, monkeypatch):
    name, _photo = _backup_then_change(client, new_entity, jpeg)
    photos_dir = client.app.state.settings.photos_dir
    real_replace = os.replace

    def fail_on_photos(src, dst):
        # simula una cartella delle foto bloccata (su Windows basta un file aperto)
        if Path(src) == photos_dir:
            raise PermissionError("cartella in uso")
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", fail_on_photos)
    assert_error(client.post(f"/api/system/backups/{name}/restore"), 500, "restore_failed")
    assert _names(client) == {"Prima del backup", "Dopo il backup"}


def test_restore_closes_the_databases_it_opens(client, new_entity, jpeg, monkeypatch):
    """Su Windows un database ancora aperto non si può cancellare."""
    name, _photo = _backup_then_change(client, new_entity, jpeg)
    opened: list[sqlite3.Connection] = []
    real_connect = sqlite3.connect

    def tracking_connect(*args, **kwargs):
        # senza questa opzione l'uso da un altro thread darebbe lo stesso errore di una chiusa
        connection = real_connect(*args, **kwargs, check_same_thread=False)
        opened.append(connection)
        return connection

    monkeypatch.setattr(sqlite3, "connect", tracking_connect)
    assert client.post(f"/api/system/backups/{name}/restore").status_code == 200

    assert opened
    for connection in opened:
        with pytest.raises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")
