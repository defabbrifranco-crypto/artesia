"""Scambio dei dati con il telefono: archivio ZIP con le immagini, importazione che aggiunge soltanto."""

from __future__ import annotations

import io
import json
import uuid
import zipfile
from datetime import UTC, datetime, timedelta

from .helpers import jpeg_bytes, upload_photo


def _uid() -> str:
    return uuid.uuid4().hex


def _iso(delta: timedelta = timedelta()) -> str:
    return (datetime.now(UTC) + delta).isoformat().replace("+00:00", "Z")


def _zip(payload: dict, files: dict[str, bytes] | None = None) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("artesia-export.json", json.dumps(payload))
        for name, data in (files or {}).items():
            archive.writestr(name, data)
    return buffer.getvalue()


def _import(client, content: bytes, *, dry_run: bool = False) -> dict:
    response = client.post(
        "/api/system/import",
        files={"file": ("telefono.zip", content, "application/zip")},
        data={"dry_run": "true" if dry_run else "false"},
    )
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["errors"] == [], report
    return report


def _phone_payload(entities: list[dict], visits: list[dict]) -> dict:
    return {
        "app": "ARTESIA",
        "format": "artesia-export",
        "format_version": 1,
        "origin": "phone",
        "sources": [],
        "relations": [],
        "collections": [],
        "entities": entities,
        "visits": visits,
    }


def _record(kind: str, values: dict, **extra) -> dict:
    return {
        "uid": _uid(),
        "kind": kind,
        "origin": "phone",
        "values": values,
        "notes": [],
        "photos": [],
        **extra,
    }


def _photo(files: dict[str, bytes], color=(10, 90, 40), **extra) -> dict:
    uid = _uid()
    files[f"photos/{uid}.jpg"] = jpeg_bytes((800, 600), color)
    return {"uid": uid, "file": f"photos/{uid}.jpg", **extra}


def _values(card: dict) -> dict:
    return {f["name"]: f["value"] for section in card["sections"] for f in section["fields"]}


def _field_trip() -> tuple[dict, dict[str, bytes]]:
    """Una visita come la prepara il telefono: artista, museo, due opere, tre foto."""
    files: dict[str, bytes] = {}
    visit_uid = _uid()
    artist = _record("artist", {"name": "Correggio"})
    museum = _record("museum", {"name": "Galleria Nazionale", "city": "Parma"})
    artwork = _record(
        "artwork",
        {"name": "La Scapiliata", "artist_id": artist["uid"], "museum_id": museum["uid"]},
        personal={"rating": 5, "favorite": True, "seen_at": "2026-12-20", "updated_at": _iso()},
        notes=[{"body": "Vista da vicino."}],
    )
    artwork["photos"] = [_photo(files, visit_uid=visit_uid)]
    untitled = _record("artwork", {"name": "Senza titolo (10:45)"}, untitled=True)
    untitled["photos"] = [_photo(files, color=(90, 10, 40), visit_uid=visit_uid)]
    visit = {
        "uid": visit_uid,
        "museum_uid": museum["uid"],
        "museum_name": "Galleria Nazionale",
        "city": "Parma",
        "visit_date": "2026-12-20",
        "notes": "Poca gente.",
        "updated_at": _iso(),
        "items": [{"entity_uid": artwork["uid"], "note": "Sala 3"}, {"entity_uid": untitled["uid"]}],
        "photos": [_photo(files, color=(10, 10, 200))],
    }
    # le opere prima dell'autore: l'ordine nel file non deve contare
    return _phone_payload([artwork, untitled, artist, museum], [visit]), files


def test_phone_export_is_imported_with_photos_and_only_once(client):
    payload, files = _field_trip()
    content = _zip(payload, files)

    dry = _import(client, content, dry_run=True)
    assert dry["created"]["entities"] == 4
    assert dry["created"]["photos"] == 3
    assert client.get("/api/entities").json()["total"] == 0
    assert client.get("/api/visits").json()["items"] == []
    assert not list(client.app.state.settings.photos_dir.glob("*/*.jpg"))

    report = _import(client, content)
    assert report["created"] == {"entities": 4, "visits": 1, "visit_items": 2, "photos": 3, "notes": 1}
    assert report["warnings"] == []

    visit = client.get("/api/visits").json()["items"][0]
    detail = client.get(f"/api/visits/{visit['id']}").json()
    assert detail["notes"] == "Poca gente."
    assert detail["museum"]["name"] == "Galleria Nazionale"
    assert [item["note"] for item in detail["items"]] == ["Sala 3", None]
    # due foto delle opere (collegate anche alla visita) e una della sola visita
    assert len(detail["photos"]) == 3

    artwork_id = detail["items"][0]["entity"]["id"]
    artwork = client.get(f"/api/entities/{artwork_id}").json()
    assert artwork["personal"]["rating"] == 5
    assert _values(artwork)["artist_id"] is not None

    again = _import(client, content)
    assert again["created"] == {}
    assert client.get("/api/entities").json()["total"] == 4
    assert len(client.get(f"/api/visits/{visit['id']}").json()["photos"]) == 3


def test_phone_import_reuses_existing_cards_and_never_overwrites(client, new_entity):
    artist = new_entity("artist", {"name": "Correggio", "nationality": "italiana"})
    artwork = new_entity(
        "artwork", {"name": "La Scapiliata", "artist_id": artist["id"], "technique": "olio su tavola"}
    )
    client.post(f"/api/entities/{artwork['id']}/notes", json={"body": "Appunto scritto sul PC."})

    files: dict[str, bytes] = {}
    phone_artist = _record("artist", {"name": "CORREGGIO"})
    phone_artwork = _record(
        "artwork",
        {
            "name": "la scapiliata",
            "artist_id": phone_artist["uid"],
            "technique": "?",
            "date_label": "1508 circa",
        },
        notes=[{"body": "Appunto dal museo."}],
    )
    phone_artwork["photos"] = [_photo(files)]
    other = _record("artwork", {"name": "La Scapiliata"})  # senza autore: opera distinta

    report = _import(client, _zip(_phone_payload([phone_artist, phone_artwork, other], []), files))
    assert report["created"] == {"entities": 1, "notes": 1, "photos": 1}

    saved = client.get(f"/api/entities/{artwork['id']}").json()
    assert saved["name"] == "La Scapiliata"
    assert _values(saved)["technique"] == "olio su tavola"
    assert _values(saved)["date_label"] == "1508 circa"  # era vuoto: si completa
    assert sorted(n["body"] for n in saved["notes"]) == ["Appunto dal museo.", "Appunto scritto sul PC."]
    assert len(saved["photos"]) == 1


def test_phone_changes_win_only_when_newer(client, new_entity):
    artwork = new_entity("artwork", {"name": "Danae"})
    url = f"/api/entities/{artwork['id']}"
    record = _record("artwork", {"name": "Danae"}, uid=artwork["uid"], origin="pc")

    def send(rating: int, when: str) -> None:
        record["personal"] = {"rating": rating, "favorite": False, "seen_at": None, "updated_at": when}
        _import(client, _zip(_phone_payload([record], [])))

    send(3, _iso())  # sul PC non c'è ancora un voto
    assert client.get(url).json()["personal"]["rating"] == 3
    send(2, _iso(timedelta(days=-1)))  # più vecchio: resta il PC
    assert client.get(url).json()["personal"]["rating"] == 3
    send(4, _iso(timedelta(minutes=5)))
    assert client.get(url).json()["personal"]["rating"] == 4


def test_phone_never_clears_a_rating_or_a_favorite(client, new_entity):
    artwork = new_entity("artwork", {"name": "Danae"})
    url = f"/api/entities/{artwork['id']}"
    record = _record("artwork", {"name": "Danae"}, uid=artwork["uid"], origin="pc")

    def send(personal: dict) -> None:
        record["personal"] = personal
        _import(client, _zip(_phone_payload([record], [])))

    send({"rating": 5, "favorite": True, "seen_at": "2026-01-10", "updated_at": _iso()})
    later = _iso(timedelta(minutes=5))
    send({"rating": None, "favorite": False, "seen_at": None, "updated_at": later})
    personal = client.get(url).json()["personal"]
    assert (personal["rating"], personal["favorite"], personal["seen_at"]) == (5, True, "2026-01-10")


def test_visit_edits_made_on_the_pc_survive_a_second_import(client):
    payload, files = _field_trip()
    _import(client, _zip(payload, files))
    visit_id = client.get("/api/visits").json()["items"][0]["id"]
    url = f"/api/visits/{visit_id}"
    changed = client.patch(url, json={"notes": "Corretto sul PC.", "visit_date": "2026-12-19"})
    assert changed.status_code == 200, changed.text

    # lo stesso file di prima non riporta indietro né la data né gli appunti
    _import(client, _zip(payload, files))
    detail = client.get(url).json()
    assert (detail["notes"], detail["visit_date"]) == ("Corretto sul PC.", "2026-12-19")

    # un appunto scritto dopo sul telefono si aggiunge; la data cambia solo se ritoccata
    visit = payload["visits"][0]
    visit["notes"] = "Aggiunto dal telefono."
    visit["updated_at"] = _iso(timedelta(minutes=5))
    _import(client, _zip(payload, files))
    detail = client.get(url).json()
    assert detail["notes"] == "Corretto sul PC.\n\nAggiunto dal telefono."
    assert detail["visit_date"] == "2026-12-19"

    visit["data_updated_at"] = _iso(timedelta(minutes=10))
    _import(client, _zip(payload, files))
    assert client.get(url).json()["visit_date"] == "2026-12-20"


def test_title_written_later_on_the_phone_reaches_the_pc(client, new_entity):
    record = _record("artwork", {"name": "Senza titolo (10:45)"}, untitled=True)
    _import(client, _zip(_phone_payload([record], [])))
    record.update(values={"name": "Danae"}, untitled=False, updated_at=_iso(timedelta(minutes=5)))
    _import(client, _zip(_phone_payload([record], [])))
    listed = client.get("/api/entities", params={"kind": "artwork"}).json()["items"]
    assert [e["name"] for e in listed] == ["Danae"]

    # una scheda nata sul PC non si rinomina dal telefono
    pc = new_entity("artwork", {"name": "La Scapiliata"})
    other = _record(
        "artwork", {"name": "Altro nome"}, uid=pc["uid"], origin="pc", updated_at=_iso(timedelta(minutes=5))
    )
    _import(client, _zip(_phone_payload([other], [])))
    assert client.get(f"/api/entities/{pc['id']}").json()["name"] == "La Scapiliata"


def test_pc_archive_for_the_phone_contains_the_photos(client, new_entity, jpeg, make_client):
    artwork = new_entity("artwork", {"name": "Danae"})
    visit = client.post("/api/visits", json={"museum_name": "Galleria", "visit_date": "2026-12-01"}).json()
    assert upload_photo(client, jpeg(), entity_id=artwork["id"], visit_id=visit["id"]).status_code == 201
    assert upload_photo(client, jpeg((500, 500), (1, 2, 3)), visit_id=visit["id"]).status_code == 201

    response = client.get("/api/system/export", params={"photos": "true"})
    assert response.status_code == 200
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    payload = json.loads(archive.read("artesia-export.json"))
    assert payload["origin"] == "pc"
    entity_photo = payload["entities"][0]["photos"][0]
    assert entity_photo["visit_uid"] == payload["visits"][0]["uid"]
    assert len(payload["visits"][0]["photos"]) == 1
    assert sorted(n for n in archive.namelist() if n.startswith("photos/")) == sorted(
        [entity_photo["file"], payload["visits"][0]["photos"][0]["file"]]
    )
    assert not list(client.app.state.settings.tmp_dir.glob("export-*"))

    # lo stesso archivio ripristina anche le foto in un archivio vuoto
    with make_client() as other:
        report = _import(other, response.content)
        assert report["created"]["photos"] == 2


def test_broken_or_unrelated_zip_is_rejected(client):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("altro.txt", "ciao")
    response = client.post(
        "/api/system/import", files={"file": ("x.zip", buffer.getvalue(), "application/zip")}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_export"
