"""Prove di esportazione e importazione in JSON."""

from __future__ import annotations

import json

from .helpers import upload_photo


def _import(client, payload: dict, *, dry_run: bool = False) -> dict:
    response = client.post(
        "/api/system/import",
        files={"file": ("export.json", json.dumps(payload).encode(), "application/json")},
        data={"dry_run": "true" if dry_run else "false"},
    )
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["errors"] == []
    return report


def _totals(client) -> dict[str, int]:
    totals = {"entities": client.get("/api/entities").json()["total"]}
    for name in ("sources", "collections", "visits"):
        totals[name] = len(client.get(f"/api/{name}").json()["items"])
    return totals


def _post(client, url: str, body: dict) -> dict:
    response = client.post(url, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def test_dry_run_saves_nothing(client, new_entity, make_client):
    teacher = new_entity("artist", {"name": "Cimabue"})
    pupil = new_entity("artist", {"name": "Giotto"})
    relation = {"target_id": pupil["id"], "type": "teacher_of"}
    _post(client, f"/api/entities/{teacher['id']}/relations", relation)
    _post(client, "/api/sources", {"title": "Catalogo"})
    _post(client, "/api/collections", {"name": "Preferiti"})
    _post(client, "/api/visits", {"museum_name": "Uffizi", "visit_date": "2026-05-01"})
    payload = client.get("/api/system/export").json()

    with make_client() as other:
        report = _import(other, payload, dry_run=True)
        assert report["created"]["sources"] == 1
        assert _totals(other) == {"entities": 0, "sources": 0, "collections": 0, "visits": 0}

        report = _import(other, payload)
        assert report["created"]["relations"] == 1
        assert _totals(other) == {"entities": 2, "sources": 1, "collections": 1, "visits": 1}


def test_import_works_when_the_archive_has_photos(client, new_entity, jpeg):
    work = new_entity("artwork", {"name": "Opera"})
    assert upload_photo(client, jpeg(), entity_id=work["id"]).status_code == 201
    payload = client.get("/api/system/export").json()

    for dry_run in (True, False):
        # le immagini ci sono già: nessun avviso
        assert _import(client, payload, dry_run=dry_run)["warnings"] == []
