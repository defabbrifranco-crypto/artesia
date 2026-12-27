"""Prove delle entità: creazione, modifica, eliminazione, scheda, tag, dati personali, appunti."""

from __future__ import annotations

from sqlalchemy import func, select

from artesia.models import Tag

from .helpers import assert_error


def _field(detail: dict, name: str) -> dict:
    for section in detail["sections"]:
        for field in section["fields"]:
            if field["name"] == name:
                return field
    raise AssertionError(f"Campo assente dalla scheda: {name}")


def _section(detail: dict, key: str) -> dict:
    return next(section for section in detail["sections"] if section["key"] == key)


def _values(detail: dict) -> dict:
    return {field["name"]: field["value"] for section in detail["sections"] for field in section["fields"]}


def test_create_artwork_with_references(client, new_entity):
    artist = new_entity("artist", {"name": "Caravaggio", "sort_name": "Merisi, Michelangelo"})
    museum = new_entity("museum", {"name": "Galleria Borghese", "city": "Roma"})
    movement = new_entity("movement", {"name": "Barocco"})
    period = new_entity("period", {"name": "Seicento"})
    place = new_entity("place", {"name": "Roma", "latitude": 41.9, "longitude": 12.5})

    response = client.post(
        "/api/entities",
        json={
            "kind": "artwork",
            "data": {
                "name": "Ragazzo con canestra di frutta",
                "title_original": "Fanciullo con canestra di frutta",
                "title_it": "Ragazzo con canestra di frutta",
                "object_type": "dipinto",
                "inventory_number": "INV 1",
                "artist_id": artist["id"],
                "attribution": "attribuito a",
                "technique": "olio su tela",
                "materials": "tela",
                "dimensions": "cm 70 × 67",
                "museum_id": museum["id"],
                "place_id": place["id"],
                "movement_id": movement["id"],
                "period_id": period["id"],
                "provenance": "Collezione Borghese.",
                "iconography": "Un giovane con una canestra di frutta.",
                "historical_context": "Roma, fine del Cinquecento.",
                "curiosities": "Documentata dal 1607.",
                "bibliography": "Catalogo della Galleria Borghese.",
                "stylistic_analysis": "Luce radente e naturalismo.",
                "summary": "Dipinto giovanile.",
                "date_label": "c. 1593",
                "date_start": 1593,
                "date_end": 1593,
                "description": "Descrizione documentata.",
                "interpretation": "Lettura critica.",
            },
            "tags": ["barocco", "Roma"],
        },
    )
    assert response.status_code == 201, response.text
    work = response.json()

    assert work["kind"] == "artwork" and work["kind_label"] == "Opera"
    assert work["name"] == "Ragazzo con canestra di frutta"
    assert work["uid"] and work["created_at"].endswith("Z")
    assert work["summary"] == "Dipinto giovanile."
    assert (work["date_label"], work["date_start"], work["date_end"]) == ("c. 1593", 1593, 1593)
    assert work["tags"] == ["Roma", "barocco"]
    assert work["photo_id"] is None and work["photo_count"] == 0
    assert work["personal"] == {"rating": None, "favorite": False, "seen_at": None}
    assert work["refs"] == {
        "artist_id": {"id": artist["id"], "name": "Caravaggio", "kind": "artist"},
        "museum_id": {"id": museum["id"], "name": "Galleria Borghese", "kind": "museum"},
        "place_id": {"id": place["id"], "name": "Roma", "kind": "place"},
        "movement_id": {"id": movement["id"], "name": "Barocco", "kind": "movement"},
        "period_id": {"id": period["id"], "name": "Seicento", "kind": "period"},
    }

    assert [section["key"] for section in work["sections"]] == [
        "identity",
        "context",
        "documented",
        "interpretation",
    ]
    assert [section["label"] for section in work["sections"]] == [
        "Identità",
        "Contesto e rapporti",
        "Documentazione",
        "Analisi e interpretazione",
    ]
    assert _field(work, "name") == {
        "name": "name",
        "label": "Titolo",
        "type": "text",
        "value": "Ragazzo con canestra di frutta",
        "ref": None,
        "options": [],
        "placeholder": "",
        "required": True,
    }
    assert _field(work, "artist_id")["ref"]["name"] == "Caravaggio"
    assert _field(work, "technique")["value"] == "olio su tela"
    assert _field(work, "object_type")["options"][0] == "dipinto"

    documented = {field["name"] for field in _section(work, "documented")["fields"]}
    assert documented == {
        "description",
        "provenance",
        "iconography",
        "historical_context",
        "curiosities",
        "bibliography",
    }
    interpretation = {field["name"] for field in _section(work, "interpretation")["fields"]}
    assert interpretation == {"interpretation", "stylistic_analysis"}

    assert work["photos"] == [] and work["relations"] == []
    assert work["notes"] == [] and work["assertions"] == []
    assert work["visits"] == [] and work["collections"] == []

    fetched = client.get(f"/api/entities/{work['id']}")
    assert fetched.status_code == 200
    assert fetched.json() == work


def test_artist_derived_dates_and_sort_name(client, new_entity):
    artist = new_entity("artist", {"name": "Caravaggio", "birth_year": 1571, "death_year": 1610})
    assert (artist["date_start"], artist["date_end"]) == (1571, 1610)
    assert artist["date_label"] == "1571 – 1610"

    birth_label = new_entity("artist", {"name": "A", "birth_label": "c. 1431"})
    assert birth_label["date_label"] == "c. 1431"
    assert birth_label["date_start"] is None and birth_label["date_end"] is None

    death_only = new_entity("artist", {"name": "B", "death_year": 1500})
    assert death_only["date_label"] == "1500"

    unknown = new_entity("artist", {"name": "C"})
    assert unknown["date_label"] is None

    # i campi data comuni sono nascosti per gli artisti e quindi non si possono inviare
    assert_error(
        client.post("/api/entities", json={"kind": "artist", "data": {"name": "D", "date_start": 1600}}),
        422,
        "unknown_field",
    )

    # l'ordinamento usa il cognome
    sorted_names = [
        item["name"] for item in client.get("/api/entities?kind=artist&sort=name").json()["items"]
    ]
    assert sorted_names == ["A", "B", "C", "Caravaggio"]
    updated = client.patch(
        f"/api/entities/{artist['id']}",
        json={"data": {"sort_name": "Merisi, Michelangelo", "death_label": "1610 ca."}},
    ).json()
    assert updated["date_label"] == "1571 – 1610 ca."
    assert [item["name"] for item in client.get("/api/entities?kind=artist&sort=name").json()["items"]] == [
        "A",
        "B",
        "C",
        "Caravaggio",
    ]


def test_simple_kind_sections(client, new_entity):
    movement = new_entity(
        "movement",
        {
            "name": "Barocco",
            "summary": "Dal Seicento.",
            "date_label": "1600–1750",
            "date_start": 1600,
            "date_end": 1750,
            "description": "Documentato.",
            "interpretation": "Interpretazione.",
        },
    )
    assert movement["kind_label"] == "Movimento artistico"
    assert [section["key"] for section in movement["sections"]] == [
        "identity",
        "documented",
        "interpretation",
    ]
    assert _values(movement)["date_start"] == 1600
    assert movement["refs"] == {}


def test_create_validation(client, new_entity):
    assert_error(
        client.post("/api/entities", json={"kind": "pittura", "data": {"name": "X"}}), 422, "unknown_kind"
    )
    assert_error(client.post("/api/entities", json={"kind": "artwork", "data": {}}), 422, "missing_name")
    assert_error(
        client.post("/api/entities", json={"kind": "artwork", "data": {"name": "   "}}),
        422,
        "missing_name",
    )

    error = assert_error(
        client.post("/api/entities", json={"kind": "artwork", "data": {"name": "X", "bogus": 1, "other": 2}}),
        422,
        "unknown_field",
    )
    assert error["details"] == {"fields": ["bogus", "other"]}

    error = assert_error(
        client.post(
            "/api/entities",
            json={
                "kind": "artwork",
                "data": {"name": "X", "date_start": "abc", "object_type": "quadro"},
            },
        ),
        422,
        "invalid_data",
    )
    assert {item["field"] for item in error["details"]} == {"date_start", "object_type"}
    assert all(item["message"] for item in error["details"])

    for data in (
        {"name": "X", "date_start": 3000},
        {"name": "X", "artist_id": "abc"},
        {"name": "X", "artist_id": 999999},
        {"name": "X", "dimensions": 12},  # accettato: convertito in testo
    ):
        response = client.post("/api/entities", json={"kind": "artwork", "data": data})
        if "dimensions" in data:
            assert response.status_code == 201
            assert _field(response.json(), "dimensions")["value"] == "12"
        else:
            assert_error(response, 422, "invalid_data")

    museum = new_entity("museum", {"name": "Museo"})
    assert_error(
        client.post(
            "/api/entities", json={"kind": "artwork", "data": {"name": "X", "artist_id": museum["id"]}}
        ),
        422,
        "invalid_data",
    )
    assert_error(
        client.post(
            "/api/entities", json={"kind": "museum", "data": {"name": "M", "website": "www.example.com"}}
        ),
        422,
        "invalid_data",
    )
    for data in (
        {"name": "P", "latitude": 91},
        {"name": "P", "longitude": -181},
        {"name": "P", "latitude": "nord"},
    ):
        assert_error(client.post("/api/entities", json={"kind": "place", "data": data}), 422, "invalid_data")

    # un numero oltre il limite dei double arriva al server come infinito: va rifiutato.
    # Il corpo è inviato come testo perché un client JSON standard non lo accetterebbe.
    assert_error(
        client.post(
            "/api/entities",
            content=b'{"kind": "place", "data": {"name": "P", "longitude": 1e400}}',
            headers={"content-type": "application/json"},
        ),
        422,
        "invalid_data",
    )

    wishlist = new_entity("museum", {"name": "Da visitare", "wishlist": "true"})
    assert _field(wishlist, "wishlist")["value"] is True
    assert_error(
        client.post("/api/entities", json={"kind": "museum", "data": {"name": "M", "wishlist": "forse"}}),
        422,
        "invalid_data",
    )


def test_empty_values_are_stored_as_null(client, new_entity):
    work = new_entity(
        "artwork",
        {"name": "  Opera  ", "technique": "   ", "title_it": None, "date_start": ""},
    )
    assert work["name"] == "Opera"
    values = _values(work)
    assert values["technique"] is None and values["title_it"] is None and values["date_start"] is None
    assert work["date_label"] is None


def test_update_is_partial(client, new_entity):
    work = new_entity(
        "artwork",
        {"name": "Opera", "technique": "olio su tela", "summary": "Sintesi", "date_start": 1500},
    )
    uid = work["uid"]

    response = client.patch(f"/api/entities/{work['id']}", json={"data": {"technique": "tempera"}})
    assert response.status_code == 200
    updated = response.json()
    assert updated["uid"] == uid
    assert updated["name"] == "Opera" and updated["summary"] == "Sintesi"
    assert updated["date_start"] == 1500
    assert _field(updated, "technique")["value"] == "tempera"

    unchanged = client.patch(f"/api/entities/{work['id']}", json={"data": {}})
    assert unchanged.status_code == 200
    assert unchanged.json() == updated

    renamed = client.patch(
        f"/api/entities/{work['id']}", json={"data": {"name": "  Nuovo titolo  "}, "tags": ["A"]}
    ).json()
    assert renamed["name"] == "Nuovo titolo" and renamed["tags"] == ["A"]

    assert_error(
        client.patch(f"/api/entities/{work['id']}", json={"data": {"name": " "}}), 422, "missing_name"
    )
    assert_error(client.patch(f"/api/entities/{work['id']}", json={}), 422, "validation_error")
    assert_error(
        client.patch(f"/api/entities/{work['id']}", json={"data": {"unknown": 1}}), 422, "unknown_field"
    )
    assert_error(client.patch("/api/entities/999999", json={"data": {}}), 404, "entity_not_found")


def test_delete_entity_and_null_references(client, new_entity):
    artist = new_entity("artist", {"name": "Autore"})
    work = new_entity("artwork", {"name": "Opera", "artist_id": artist["id"]})
    assert work["refs"]["artist_id"]["name"] == "Autore"

    assert client.delete(f"/api/entities/{artist['id']}").status_code == 204
    assert_error(client.get(f"/api/entities/{artist['id']}"), 404, "entity_not_found")
    assert_error(client.delete(f"/api/entities/{artist['id']}"), 404, "entity_not_found")

    orphan = client.get(f"/api/entities/{work['id']}").json()
    assert orphan["refs"] == {}
    assert _field(orphan, "artist_id")["value"] is None

    assert client.delete(f"/api/entities/{work['id']}").status_code == 204
    assert client.get("/api/entities").json()["total"] == 0


def test_tags(client, new_entity):
    work = new_entity("artwork", {"name": "Opera"}, tags=["Roma", "roma", "  barocco  ", "", "x" * 80])
    assert work["tags"] == ["Roma", "barocco", "x" * 64]

    response = client.put(f"/api/entities/{work['id']}/tags", json={"tags": ["  Venezia  ", "Roma"]})
    assert response.status_code == 200
    assert response.json() == {"tags": ["Venezia", "Roma"]}
    assert client.get(f"/api/entities/{work['id']}").json()["tags"] == ["Roma", "Venezia"]

    assert_error(
        client.put(f"/api/entities/{work['id']}/tags", json={"tags": [f"tag {n}" for n in range(51)]}),
        422,
        "too_many_tags",
    )
    assert_error(
        client.put(f"/api/entities/{work['id']}/tags", json={"tags": "roma"}), 422, "validation_error"
    )
    assert_error(client.put("/api/entities/999999/tags", json={"tags": []}), 404, "entity_not_found")

    cleared = client.put(f"/api/entities/{work['id']}/tags", json={"tags": []})
    assert cleared.json() == {"tags": []}
    with client.app.state.session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Tag)) == 0


def test_personal_data(client, new_entity):
    work = new_entity("artwork", {"name": "Opera"})
    assert client.get(f"/api/entities/{work['id']}/personal").json() == {
        "rating": None,
        "favorite": False,
        "seen_at": None,
    }

    response = client.put(
        f"/api/entities/{work['id']}/personal",
        json={"rating": 4, "favorite": True, "seen_at": "2026-01-05"},
    )
    assert response.status_code == 200
    assert response.json() == {"rating": 4, "favorite": True, "seen_at": "2026-01-05"}
    assert client.get(f"/api/entities/{work['id']}").json()["personal"]["rating"] == 4

    reset = client.put(f"/api/entities/{work['id']}/personal", json={})
    assert reset.json() == {"rating": None, "favorite": False, "seen_at": None}

    assert_error(
        client.put(f"/api/entities/{work['id']}/personal", json={"rating": 0}), 422, "validation_error"
    )
    assert_error(
        client.put(f"/api/entities/{work['id']}/personal", json={"rating": 6}), 422, "validation_error"
    )
    assert_error(
        client.put(f"/api/entities/{work['id']}/personal", json={"seen_at": "ieri"}), 422, "validation_error"
    )
    assert_error(client.put("/api/entities/999999/personal", json={}), 404, "entity_not_found")
    assert_error(client.get("/api/entities/999999/personal"), 404, "entity_not_found")


def test_notes(client, new_entity):
    work = new_entity("artwork", {"name": "Opera"})
    first = client.post(f"/api/entities/{work['id']}/notes", json={"body": "  Primo appunto  "})
    assert first.status_code == 201
    note = first.json()
    assert note["body"] == "Primo appunto"
    assert note["entity_id"] == work["id"] and note["visit_id"] is None
    assert note["created_at"].endswith("Z") and note["updated_at"].endswith("Z")

    second = client.post(f"/api/entities/{work['id']}/notes", json={"body": "Secondo"}).json()
    listed = client.get(f"/api/entities/{work['id']}/notes").json()["items"]
    assert [item["id"] for item in listed] == [second["id"], note["id"]]
    assert [item["id"] for item in client.get(f"/api/entities/{work['id']}").json()["notes"]] == [
        second["id"],
        note["id"],
    ]

    edited = client.patch(f"/api/notes/{note['id']}", json={"body": "Corretto"})
    assert edited.status_code == 200 and edited.json()["body"] == "Corretto"

    assert_error(client.post(f"/api/entities/{work['id']}/notes", json={"body": "   "}), 422, "empty_note")
    assert_error(client.post(f"/api/entities/{work['id']}/notes", json={"body": ""}), 422, "validation_error")
    assert_error(
        client.post(f"/api/entities/{work['id']}/notes", json={"body": "x" * 20001}),
        422,
        "validation_error",
    )
    assert_error(client.patch(f"/api/notes/{note['id']}", json={"body": " "}), 422, "empty_note")
    assert_error(client.patch("/api/notes/999999", json={"body": "x"}), 404, "note_not_found")
    assert_error(client.post("/api/entities/999999/notes", json={"body": "x"}), 404, "entity_not_found")
    assert_error(client.get("/api/entities/999999/notes"), 404, "entity_not_found")

    assert client.delete(f"/api/notes/{second['id']}").status_code == 204
    assert_error(client.delete(f"/api/notes/{second['id']}"), 404, "note_not_found")
    assert len(client.get(f"/api/entities/{work['id']}/notes").json()["items"]) == 1


def test_assertions_keep_status_and_source(client, new_entity):
    work = new_entity("artwork", {"name": "Opera"})
    source = client.post(
        "/api/sources",
        json={"title": "Catalogo", "source_type": "museum_catalog", "reliability": "high"},
    ).json()

    plain = client.post(
        f"/api/entities/{work['id']}/assertions",
        json={"field": "attribution", "value": "  Attribuito a Caravaggio  "},
    )
    assert plain.status_code == 201
    assert plain.json()["status"] == "documented"
    assert plain.json()["value"] == "Attribuito a Caravaggio"
    assert plain.json()["source"] is None and plain.json()["reliability"] is None

    cited = client.post(
        f"/api/entities/{work['id']}/assertions",
        json={
            "field": "date",
            "value": "1593",
            "source_id": source["id"],
            "status": "hypothesis",
            "reliability": "medium",
            "note": "  Da verificare  ",
        },
    ).json()
    assert cited["status"] == "hypothesis" and cited["reliability"] == "medium"
    assert cited["note"] == "Da verificare"
    assert cited["source"]["id"] == source["id"] and cited["source"]["title"] == "Catalogo"

    listed = client.get(f"/api/entities/{work['id']}/assertions").json()["items"]
    assert [item["id"] for item in listed] == [plain.json()["id"], cited["id"]]
    assert [item["id"] for item in client.get(f"/api/entities/{work['id']}").json()["assertions"]] == [
        plain.json()["id"],
        cited["id"],
    ]

    assert_error(
        client.post(
            f"/api/entities/{work['id']}/assertions",
            json={"field": "date", "value": "1593", "status": "forse"},
        ),
        422,
        "invalid_status",
    )
    assert_error(
        client.post(
            f"/api/entities/{work['id']}/assertions",
            json={"field": "date", "value": "1593", "reliability": "altissima"},
        ),
        422,
        "invalid_reliability",
    )
    assert_error(
        client.post(
            f"/api/entities/{work['id']}/assertions",
            json={"field": "date", "value": "1593", "source_id": 999999},
        ),
        422,
        "invalid_reference",
    )
    assert_error(
        client.post(f"/api/entities/{work['id']}/assertions", json={"field": "  ", "value": "x"}),
        422,
        "invalid_assertion",
    )
    assert_error(
        client.post(f"/api/entities/{work['id']}/assertions", json={"field": "date", "value": ""}),
        422,
        "validation_error",
    )
    assert_error(client.get("/api/entities/999999/assertions"), 404, "entity_not_found")

    assert client.delete(f"/api/assertions/{cited['id']}").status_code == 204
    assert_error(client.delete(f"/api/assertions/{cited['id']}"), 404, "assertion_not_found")
    assert len(client.get(f"/api/entities/{work['id']}/assertions").json()["items"]) == 1
