"""Prove delle relazioni fra entità: direzioni, etichette, duplicati, vincoli sui tipi."""

from __future__ import annotations

from .helpers import assert_error


def test_relation_directions_and_labels(client, new_entity):
    maestro = new_entity("artist", {"name": "Maestro"})
    allievo = new_entity("artist", {"name": "Allievo"})

    response = client.post(
        f"/api/entities/{maestro['id']}/relations",
        json={"target_id": allievo["id"], "type": "teacher_of", "note": "  dal 1500  "},
    )
    assert response.status_code == 201
    groups = response.json()["relations"]
    assert len(groups) == 1
    group = groups[0]
    assert group["type"] == "teacher_of"
    assert group["direction"] == "out"
    assert group["label"] == "maestro di"
    assert group["symmetric"] is False
    assert len(group["items"]) == 1
    item = group["items"][0]
    assert item["entity"]["name"] == "Allievo"
    assert item["entity"]["kind"] == "artist"
    assert item["note"] == "dal 1500"
    assert item["citation"] is None

    inverse = client.get(f"/api/entities/{allievo['id']}/related").json()["relations"]
    assert len(inverse) == 1
    assert inverse[0]["type"] == "teacher_of"
    assert inverse[0]["direction"] == "in"
    assert inverse[0]["label"] == "allievo di"
    assert inverse[0]["items"][0]["entity"]["name"] == "Maestro"

    detail = client.get(f"/api/entities/{maestro['id']}").json()
    assert detail["relations"] == groups


def test_relations_are_grouped_by_type_and_direction(client, new_entity):
    a = new_entity("artist", {"name": "A"})
    b = new_entity("artist", {"name": "B"})
    c = new_entity("artist", {"name": "C"})
    client.post(f"/api/entities/{a['id']}/relations", json={"target_id": b["id"], "type": "teacher_of"})
    client.post(f"/api/entities/{c['id']}/relations", json={"target_id": a["id"], "type": "teacher_of"})
    client.post(f"/api/entities/{a['id']}/relations", json={"target_id": c["id"], "type": "influenced"})
    client.post(f"/api/entities/{a['id']}/relations", json={"target_id": b["id"], "type": "influenced"})

    groups = client.get(f"/api/entities/{a['id']}/related").json()["relations"]
    summary = {
        (group["type"], group["direction"], group["label"]): [
            item["entity"]["name"] for item in group["items"]
        ]
        for group in groups
    }
    assert summary == {
        ("teacher_of", "out", "maestro di"): ["B"],
        ("teacher_of", "in", "allievo di"): ["C"],
        ("influenced", "out", "ha influenzato"): ["B", "C"],
    }


def test_symmetric_relations(client, new_entity):
    a = new_entity("artist", {"name": "A"})
    b = new_entity("artist", {"name": "B"})
    created = client.post(
        f"/api/entities/{a['id']}/relations", json={"target_id": b["id"], "type": "contemporary_of"}
    )
    assert created.status_code == 201
    group = created.json()["relations"][0]
    assert group["direction"] == "both" and group["symmetric"] is True
    assert group["label"] == "contemporaneo di"

    other_side = client.get(f"/api/entities/{b['id']}/related").json()["relations"]
    assert other_side[0]["items"][0]["entity"]["name"] == "A"

    assert_error(
        client.post(
            f"/api/entities/{b['id']}/relations", json={"target_id": a["id"], "type": "contemporary_of"}
        ),
        409,
        "duplicate_relation",
    )
    assert_error(
        client.post(
            f"/api/entities/{a['id']}/relations", json={"target_id": b["id"], "type": "contemporary_of"}
        ),
        409,
        "duplicate_relation",
    )


def test_duplicates_are_rejected(client, new_entity):
    maestro = new_entity("artist", {"name": "Maestro"})
    allievo = new_entity("artist", {"name": "Allievo"})
    body = {"target_id": allievo["id"], "type": "teacher_of"}
    assert client.post(f"/api/entities/{maestro['id']}/relations", json=body).status_code == 201

    assert_error(
        client.post(f"/api/entities/{maestro['id']}/relations", json=body), 409, "duplicate_relation"
    )
    assert_error(
        client.post(
            f"/api/entities/{allievo['id']}/relations",
            json={"target_id": maestro["id"], "type": "student_of"},
        ),
        409,
        "duplicate_relation",
    )
    # la stessa coppia con un altro tipo è ammessa
    assert (
        client.post(
            f"/api/entities/{maestro['id']}/relations",
            json={"target_id": allievo["id"], "type": "influenced"},
        ).status_code
        == 201
    )


def test_relation_validation(client, new_entity):
    artist = new_entity("artist", {"name": "Artista"})
    other_artist = new_entity("artist", {"name": "Altro artista"})
    work = new_entity("artwork", {"name": "Opera"})
    subject = new_entity("subject", {"name": "Soggetto"})

    assert_error(
        client.post(
            f"/api/entities/{artist['id']}/relations", json={"target_id": artist["id"], "type": "influenced"}
        ),
        422,
        "invalid_relation",
    )
    assert_error(
        client.post(
            f"/api/entities/{artist['id']}/relations",
            json={"target_id": other_artist["id"], "type": "created_by"},
        ),
        422,
        "invalid_relation",
    )
    assert_error(
        client.post(
            f"/api/entities/{work['id']}/relations", json={"target_id": artist["id"], "type": "teacher_of"}
        ),
        422,
        "invalid_relation",
    )
    assert_error(
        client.post(
            f"/api/entities/{work['id']}/relations", json={"target_id": subject["id"], "type": "depicted_in"}
        ),
        422,
        "invalid_relation",
    )
    assert_error(
        client.post(
            f"/api/entities/{artist['id']}/relations",
            json={"target_id": other_artist["id"], "type": "sposato_con"},
        ),
        422,
        "unknown_relation_type",
    )
    assert_error(
        client.post(
            f"/api/entities/{artist['id']}/relations", json={"target_id": 999999, "type": "influenced"}
        ),
        404,
        "entity_not_found",
    )
    assert_error(
        client.post("/api/entities/999999/relations", json={"target_id": artist["id"], "type": "influenced"}),
        404,
        "entity_not_found",
    )
    assert_error(
        client.post(f"/api/entities/{artist['id']}/relations", json={"target_id": other_artist["id"]}),
        422,
        "validation_error",
    )
    assert client.get(f"/api/entities/{artist['id']}/related").json() == {"relations": []}
    assert_error(client.get("/api/entities/999999/related"), 404, "entity_not_found")

    # la direzione giusta è accettata
    assert (
        client.post(
            f"/api/entities/{work['id']}/relations", json={"target_id": artist["id"], "type": "created_by"}
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/entities/{subject['id']}/relations", json={"target_id": work["id"], "type": "depicted_in"}
        ).status_code
        == 201
    )
    # la stessa relazione espressa dall'altro lato è un duplicato
    assert_error(
        client.post(
            f"/api/entities/{artist['id']}/relations", json={"target_id": work["id"], "type": "creator_of"}
        ),
        409,
        "duplicate_relation",
    )
    # la scheda dell'opera vede "opera di" (autore) e "raffigura" (soggetto, relazione creata dal soggetto)
    labels = [
        group["label"] for group in client.get(f"/api/entities/{work['id']}/related").json()["relations"]
    ]
    assert sorted(labels) == ["opera di", "raffigura"]
    # la scheda del soggetto vede la stessa relazione come "raffigurato in"
    subject_labels = [
        group["label"]
        for group in client.get(f"/api/entities/{subject['id']}/related").json()["relations"]
    ]
    assert subject_labels == ["raffigurato in"]


def test_relation_citation(client, new_entity):
    a = new_entity("artist", {"name": "A"})
    b = new_entity("artist", {"name": "B"})
    source = client.post("/api/sources", json={"title": "Storia dell'arte", "year": 1990}).json()

    created = client.post(
        f"/api/entities/{a['id']}/relations",
        json={"target_id": b["id"], "type": "influenced", "citation_id": source["id"]},
    )
    assert created.status_code == 201
    item = created.json()["relations"][0]["items"][0]
    assert item["citation"] == {"id": source["id"], "title": "Storia dell'arte"}

    assert_error(
        client.post(
            f"/api/entities/{a['id']}/relations",
            json={"target_id": b["id"], "type": "teacher_of", "citation_id": 999999},
        ),
        422,
        "invalid_reference",
    )


def test_delete_relation_and_cascade(client, new_entity):
    a = new_entity("artist", {"name": "A"})
    b = new_entity("artist", {"name": "B"})
    c = new_entity("artist", {"name": "C"})
    first = client.post(
        f"/api/entities/{a['id']}/relations", json={"target_id": b["id"], "type": "influenced"}
    ).json()["relations"][0]["items"][0]["relation_id"]
    client.post(f"/api/entities/{a['id']}/relations", json={"target_id": c["id"], "type": "influenced"})

    assert client.delete(f"/api/relations/{first}").status_code == 204
    assert_error(client.delete(f"/api/relations/{first}"), 404, "relation_not_found")
    remaining = client.get(f"/api/entities/{a['id']}/related").json()["relations"]
    assert [item["entity"]["name"] for item in remaining[0]["items"]] == ["C"]

    # eliminando un'entità spariscono le relazioni che la coinvolgono
    assert client.delete(f"/api/entities/{c['id']}").status_code == 204
    assert client.get(f"/api/entities/{a['id']}/related").json() == {"relations": []}
    assert client.get(f"/api/entities/{b['id']}/related").json() == {"relations": []}
    assert client.get("/api/home").json()["counts"]["relations"] == 0
