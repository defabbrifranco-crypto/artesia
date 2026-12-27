"""Prove della ricerca: testo, filtri combinabili, ordinamenti, paginazione, indice."""

from __future__ import annotations

from sqlalchemy import text

from .helpers import assert_error


def _names(response) -> set[str]:
    assert response.status_code == 200, response.text
    return {item["name"] for item in response.json()["items"]}


def _archive(client, new_entity) -> dict:
    """Crea un piccolo archivio di prova e restituisce le entità per nome logico."""
    data = {}
    data["place"] = new_entity("place", {"name": "Parma"})
    data["other_place"] = new_entity("place", {"name": "Bologna"})
    data["museum"] = new_entity("museum", {"name": "Galleria Nazionale", "place_id": data["place"]["id"]})
    data["museum2"] = new_entity(
        "museum", {"name": "Museo di Bologna", "place_id": data["other_place"]["id"]}
    )
    data["movement"] = new_entity("movement", {"name": "Rinascimento"})
    data["period"] = new_entity("period", {"name": "Cinquecento"})
    data["subject"] = new_entity("subject", {"name": "Maddalena"})
    data["artist"] = new_entity(
        "artist",
        {
            "name": "Correggio",
            "movement_id": data["movement"]["id"],
            "period_id": data["period"]["id"],
            "birth_place_id": data["other_place"]["id"],
        },
    )
    data["work1"] = new_entity(
        "artwork",
        {
            "name": "Madonna di San Girolamo",
            "object_type": "dipinto",
            "artist_id": data["artist"]["id"],
            "museum_id": data["museum"]["id"],
            "movement_id": data["movement"]["id"],
            "period_id": data["period"]["id"],
            "technique": "olio su tavola",
            "materials": "legno di pioppo",
            "date_start": 1527,
            "date_end": 1528,
        },
        tags=["parma", "capolavoro"],
    )
    data["work2"] = new_entity(
        "artwork",
        {
            "name": "Scultura di Bologna",
            "object_type": "scultura",
            "museum_id": data["museum2"]["id"],
            "technique": "marmo",
            "date_start": 1600,
        },
    )
    data["work3"] = new_entity(
        "artwork",
        {"name": "Bozzetto", "object_type": "disegno", "place_id": data["place"]["id"]},
    )
    assert (
        client.post(
            f"/api/entities/{data['work1']['id']}/relations",
            json={"target_id": data["subject"]["id"], "type": "depicts"},
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/entities/{data['work2']['id']}/relations",
            json={"target_id": data["artist"]["id"], "type": "related_to"},
        ).status_code
        == 201
    )
    return data


# --- testo ----------------------------------------------------------------------------


def test_text_search_ignores_case_and_accents_and_matches_prefixes(client, new_entity):
    new_entity("artwork", {"name": "Città di Parma", "summary": "Veduta"})
    new_entity("artist", {"name": "Édouard Manet", "nationality": "francese"})
    new_entity("artwork", {"name": "La colazione sull'erba", "technique": "olio su tela"})

    assert _names(client.get("/api/entities", params={"q": "citta"})) == {"Città di Parma"}
    assert _names(client.get("/api/entities", params={"q": "MANET"})) == {"Édouard Manet"}
    assert _names(client.get("/api/entities", params={"q": "edouard"})) == {"Édouard Manet"}
    assert _names(client.get("/api/entities", params={"q": "parm"})) == {"Città di Parma"}
    assert _names(client.get("/api/entities", params={"q": "colazione"})) == {"La colazione sull'erba"}
    assert _names(client.get("/api/entities", params={"q": "olio"})) == {"La colazione sull'erba"}
    assert _names(client.get("/api/entities", params={"q": "tela"})) == {"La colazione sull'erba"}
    assert _names(client.get("/api/entities", params={"q": "francese"})) == {"Édouard Manet"}


def test_all_words_must_match(client, new_entity):
    new_entity("artist", {"name": "Édouard Manet", "nationality": "francese"})
    new_entity("artwork", {"name": "Città di Parma"})
    assert _names(client.get("/api/entities", params={"q": "manet francese"})) == {"Édouard Manet"}
    assert _names(client.get("/api/entities", params={"q": "manet parma"})) == set()
    assert _names(client.get("/api/entities", params={"q": "manet, parma!"})) == set()


def test_results_carry_score_and_snippet(client, new_entity):
    new_entity(
        "artwork",
        {"name": "Opera", "iconography": "Un giovane con una canestra di frutta sullo sfondo"},
    )
    item = client.get("/api/entities", params={"q": "canestra"}).json()["items"][0]
    assert isinstance(item["score"], float)
    assert "<mark>canestra</mark>" in item["snippet"]

    plain = client.get("/api/entities").json()["items"][0]
    assert plain["score"] is None and plain["snippet"] is None


def test_queries_without_words_list_everything(client, new_entity):
    new_entity("artwork", {"name": "Opera"})
    for query in ("...", "  ", "???", "-", "«»"):
        body = client.get("/api/entities", params={"q": query}).json()
        assert body["total"] == 1, query
        assert body["items"][0]["score"] is None, query
    assert client.get("/api/entities?q=").json()["total"] == 1


def test_long_queries_use_the_first_sixteen_words(client, new_entity):
    words = " ".join(f"parola{n}" for n in range(16))
    new_entity("artwork", {"name": "Parma", "summary": words})
    fifteen = " ".join(f"parola{n}" for n in range(15))
    # 17 parole: la diciassettesima ("esclusa") è ignorata, altrimenti non si troverebbe nulla
    assert _names(client.get("/api/entities", params={"q": f"parma {fifteen} esclusa"})) == {"Parma"}
    # 17 parole con "esclusa" in testa: la sedicesima conta ancora, quindi nessun risultato
    assert _names(client.get("/api/entities", params={"q": f"esclusa parma {fifteen}"})) == set()
    # tutte le parole dell'opera, senza limiti: la ricerca funziona
    assert _names(client.get("/api/entities", params={"q": f"parma {words}"})) == {"Parma"}


def test_search_indexes_linked_names(client, new_entity):
    artist = new_entity("artist", {"name": "Caravaggio"})
    museum = new_entity("museum", {"name": "Galleria Borghese"})
    new_entity("artwork", {"name": "Canestra", "artist_id": artist["id"], "museum_id": museum["id"]})
    new_entity("artwork", {"name": "Altra opera"})

    assert _names(client.get("/api/entities", params={"q": "caravaggio"})) == {"Caravaggio", "Canestra"}
    assert _names(client.get("/api/entities", params={"q": "borghese"})) == {
        "Galleria Borghese",
        "Canestra",
    }

    renamed = client.patch(f"/api/entities/{artist['id']}", json={"data": {"name": "Michelangelo Merisi"}})
    assert renamed.status_code == 200
    assert _names(client.get("/api/entities", params={"q": "caravaggio"})) == set()
    assert _names(client.get("/api/entities", params={"q": "merisi"})) == {
        "Michelangelo Merisi",
        "Canestra",
    }

    assert client.delete(f"/api/entities/{artist['id']}").status_code == 204
    assert _names(client.get("/api/entities", params={"q": "merisi"})) == set()
    assert _names(client.get("/api/entities", params={"q": "borghese"})) == {
        "Galleria Borghese",
        "Canestra",
    }

    assert client.post("/api/system/reindex").json() == {"entities": 3}
    assert _names(client.get("/api/entities", params={"q": "borghese"})) == {
        "Galleria Borghese",
        "Canestra",
    }


def test_index_follows_updates_and_deletions(client, new_entity):
    work = new_entity("artwork", {"name": "Titolo vecchio", "technique": "olio"})
    assert _names(client.get("/api/entities", params={"q": "vecchio"})) == {"Titolo vecchio"}

    client.patch(
        f"/api/entities/{work['id']}", json={"data": {"name": "Titolo nuovo", "technique": "tempera"}}
    )
    assert _names(client.get("/api/entities", params={"q": "vecchio"})) == set()
    assert _names(client.get("/api/entities", params={"q": "nuovo"})) == {"Titolo nuovo"}
    assert _names(client.get("/api/entities", params={"q": "olio"})) == set()
    assert _names(client.get("/api/entities", params={"q": "tempera"})) == {"Titolo nuovo"}

    assert client.delete(f"/api/entities/{work['id']}").status_code == 204
    assert client.get("/api/entities", params={"q": "nuovo"}).json()["total"] == 0


def test_reindex_restores_the_index(client, new_entity):
    new_entity("artwork", {"name": "Opera"})
    with client.app.state.session_factory() as session:
        session.execute(text("DELETE FROM search_index"))
        session.commit()
    assert client.get("/api/entities", params={"q": "opera"}).json()["total"] == 0

    assert client.post("/api/system/reindex").json() == {"entities": 1}
    assert _names(client.get("/api/entities", params={"q": "opera"})) == {"Opera"}


# --- filtri ---------------------------------------------------------------------------


def test_filters_by_kind_and_direct_fields(client, new_entity):
    data = _archive(client, new_entity)
    get = lambda **params: _names(client.get("/api/entities", params=params))  # noqa: E731

    assert get(kind="artwork") == {
        "Madonna di San Girolamo",
        "Scultura di Bologna",
        "Bozzetto",
    }
    assert get(kind="museum") == {"Galleria Nazionale", "Museo di Bologna"}
    assert get(kind="inesistente") == set()
    assert get(artist_id=data["artist"]["id"]) == {"Madonna di San Girolamo"}
    assert get(museum_id=data["museum"]["id"]) == {"Madonna di San Girolamo"}
    assert get(museum_id=data["museum2"]["id"]) == {"Scultura di Bologna"}
    assert get(object_type="dipinto") == {"Madonna di San Girolamo"}
    assert get(object_type="scultura") == {"Scultura di Bologna"}
    assert get(technique="olio") == {"Madonna di San Girolamo"}
    assert get(technique="legno") == {"Madonna di San Girolamo"}
    assert get(technique="marmo") == {"Scultura di Bologna"}
    assert get(technique="inesistente") == set()
    assert get(movement_id=data["movement"]["id"]) == {"Madonna di San Girolamo", "Correggio"}
    assert get(period_id=data["period"]["id"]) == {"Madonna di San Girolamo", "Correggio"}


def test_filters_by_place_subject_and_relation(client, new_entity):
    data = _archive(client, new_entity)
    get = lambda **params: _names(client.get("/api/entities", params=params))  # noqa: E731

    assert get(place_id=data["place"]["id"]) == {
        "Parma",
        "Galleria Nazionale",
        "Madonna di San Girolamo",
        "Bozzetto",
    }
    assert get(place_id=data["other_place"]["id"]) == {
        "Bologna",
        "Museo di Bologna",
        "Scultura di Bologna",
        "Correggio",
    }
    assert get(subject_id=data["subject"]["id"]) == {"Madonna di San Girolamo"}
    assert get(related_id=data["subject"]["id"]) == {"Madonna di San Girolamo"}
    assert get(related_id=data["artist"]["id"]) == {"Scultura di Bologna"}
    assert get(related_id=data["work1"]["id"]) == {"Maddalena"}


def test_filters_by_date(client, new_entity):
    _archive(client, new_entity)
    get = lambda **params: _names(client.get("/api/entities", params=params))  # noqa: E731

    assert get(date_from=1528) == {"Madonna di San Girolamo", "Scultura di Bologna"}
    assert get(date_from=1600) == {"Scultura di Bologna"}
    assert get(date_to=1528) == {"Madonna di San Girolamo"}
    assert get(date_to=1600) == {"Madonna di San Girolamo", "Scultura di Bologna"}
    assert get(date_from=1500, date_to=1550) == {"Madonna di San Girolamo"}
    assert get(date_from=1500, date_to=1550, kind="artwork") == {"Madonna di San Girolamo"}


def test_filters_by_personal_data(client, new_entity):
    data = _archive(client, new_entity)
    get = lambda **params: _names(client.get("/api/entities", params=params))  # noqa: E731
    all_names = {
        "Parma",
        "Bologna",
        "Galleria Nazionale",
        "Museo di Bologna",
        "Rinascimento",
        "Cinquecento",
        "Maddalena",
        "Correggio",
        "Madonna di San Girolamo",
        "Scultura di Bologna",
        "Bozzetto",
    }

    assert get(tag="parma") == {"Madonna di San Girolamo"}
    assert get(tag="PARMA") == {"Madonna di San Girolamo"}
    assert get(tag="inesistente") == set()
    assert get(favorite=True) == set()
    assert get(seen=True) == set()
    assert get(seen=False) == all_names

    assert (
        client.put(
            f"/api/entities/{data['work1']['id']}/personal",
            json={"favorite": True, "seen_at": "2026-01-05"},
        ).status_code
        == 200
    )
    assert client.put(f"/api/entities/{data['work2']['id']}/personal", json={"rating": 3}).status_code == 200
    assert get(favorite=True) == {"Madonna di San Girolamo"}
    assert get(favorite=False) == all_names
    assert get(seen=True) == {"Madonna di San Girolamo"}
    assert get(seen=False) == all_names - {"Madonna di San Girolamo"}

    collection = client.post("/api/collections", json={"name": "Preferiti"}).json()
    assert (
        client.post(
            f"/api/collections/{collection['id']}/items", json={"entity_id": data["work3"]["id"]}
        ).status_code
        == 201
    )
    assert get(collection_id=collection["id"]) == {"Bozzetto"}
    assert get(collection_id=999999) == set()


def test_filters_combine_with_text_and_each_other(client, new_entity):
    data = _archive(client, new_entity)
    get = lambda **params: _names(client.get("/api/entities", params=params))  # noqa: E731

    assert get(q="madonna", museum_id=data["museum"]["id"]) == {"Madonna di San Girolamo"}
    assert get(q="madonna", museum_id=data["museum2"]["id"]) == set()
    assert get(
        kind="artwork",
        artist_id=data["artist"]["id"],
        date_from=1500,
        date_to=1550,
        tag="parma",
        object_type="dipinto",
    ) == {"Madonna di San Girolamo"}
    assert get(kind="artwork", object_type="scultura", tag="parma") == set()


# --- ordinamento e paginazione -------------------------------------------------------


def test_sorting(client, new_entity):
    new_entity("artwork", {"name": "Zeta", "date_start": 1600})
    new_entity("artwork", {"name": "Émile", "date_start": 1500})
    new_entity("artwork", {"name": "Anna"})
    new_entity("artwork", {"name": "ècco", "date_start": 1550})

    def ordered(sort: str, **params) -> list[str]:
        response = client.get("/api/entities", params={"sort": sort, **params})
        assert response.status_code == 200, response.text
        return [item["name"] for item in response.json()["items"]]

    assert ordered("name") == ["Anna", "ècco", "Émile", "Zeta"]
    assert ordered("relevance") == ["Anna", "ècco", "Émile", "Zeta"]
    assert ordered("newest") == ["ècco", "Anna", "Émile", "Zeta"]
    assert ordered("oldest") == ["Zeta", "Émile", "Anna", "ècco"]
    assert ordered("date") == ["Émile", "ècco", "Zeta", "Anna"]
    assert ordered("relevance", q="anna") == ["Anna"]

    assert_error(client.get("/api/entities?sort=casuale"), 422, "invalid_sort")


def test_pagination(client, new_entity):
    for n in range(5):
        new_entity("artwork", {"name": f"Opera {n}"})
    expected = [f"Opera {n}" for n in range(5)]

    first = client.get("/api/entities?sort=name&limit=2&offset=0").json()
    second = client.get("/api/entities?sort=name&limit=2&offset=2").json()
    last = client.get("/api/entities?sort=name&limit=2&offset=4").json()
    beyond = client.get("/api/entities?sort=name&limit=2&offset=10").json()

    assert first["total"] == second["total"] == last["total"] == beyond["total"] == 5
    assert first["limit"] == 2 and first["offset"] == 0 and second["offset"] == 2
    assert [item["name"] for item in first["items"] + second["items"] + last["items"]] == expected
    assert len(last["items"]) == 1
    assert beyond["items"] == []


def test_search_endpoint_matches_entities_endpoint(client, new_entity):
    _archive(client, new_entity)
    params = {"q": "parma", "kind": "artwork", "sort": "name", "limit": 10}
    assert (
        client.get("/api/search", params=params).json() == client.get("/api/entities", params=params).json()
    )
    assert client.get("/api/search").json()["total"] == 11


def test_date_to_includes_entries_with_only_an_end_date(client, new_entity):
    new_entity("artwork", {"name": "Ante 1503", "date_end": 1503})
    assert _names(client.get("/api/entities", params={"date_to": 1600})) == {"Ante 1503"}
    assert _names(client.get("/api/entities", params={"date_to": 1400})) == set()
