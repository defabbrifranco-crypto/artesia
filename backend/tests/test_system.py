"""Prove di sistema: stato, moduli, registro dei tipi, schermata iniziale, sicurezza HTTP, risorse statiche."""  # noqa: E501

from __future__ import annotations

from pathlib import Path

import pytest

from artesia.modules import base as modules
from artesia.modules.base import OcrResult

from .helpers import assert_error

ALL_KINDS = {
    "artwork",
    "artist",
    "museum",
    "place",
    "movement",
    "period",
    "school",
    "technique",
    "subject",
    "patron",
    "concept",
}


class FakeOcr:
    """Motore OCR finto, usato solo per provare il registro dei moduli."""

    name = "fake"

    def recognize(self, image_path: Path) -> OcrResult:
        return OcrResult(text="", language="it")


# --- stato e moduli -------------------------------------------------------------------


def test_health(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["app"] == "ARTESIA"
    assert body["version"]
    assert body["time"].endswith("Z")


def test_modules_are_declared_unavailable(client):
    body = client.get("/api/modules").json()
    assert [m["name"] for m in body["modules"]] == [
        "ocr",
        "label_parser",
        "image_matcher",
        "recognizer",
        "catalog",
        "ai",
    ]
    for module in body["modules"]:
        assert module["available"] is False
        assert module["phase"] in (2, 3)
        assert module["label"] and module["description"] and module["reason"]


def test_registered_module_is_listed_and_can_be_removed(client):
    assert modules.available("ocr") == []
    modules.register("ocr", FakeOcr())
    try:
        listed = [m for m in client.get("/api/modules").json()["modules"] if m["available"]]
        assert [m["name"] for m in listed] == ["ocr:fake"]
        assert modules.get("ocr").name == "fake"
        assert modules.get("ocr", "fake") is not None
        assert modules.get("ocr", "altro") is None
    finally:
        modules.unregister("ocr", "fake")
    assert modules.available("ocr") == []
    assert modules.get("ocr") is None
    assert all(m["available"] is False for m in client.get("/api/modules").json()["modules"])


def test_register_rejects_invalid_modules():
    class Incomplete:
        name = "incomplete"

    with pytest.raises(TypeError):
        modules.register("ocr", Incomplete())
    with pytest.raises(ValueError):
        modules.register("unknown_type", FakeOcr())
    modules.unregister("unknown_type", "fake")  # non solleva errori


# --- registro dei tipi ---------------------------------------------------------------


def test_kinds_registry(client):
    body = client.get("/api/kinds").json()
    assert list(body["sections"]) == ["identity", "context", "documented", "interpretation"]
    kinds = {kind["name"]: kind for kind in body["kinds"]}
    assert set(kinds) == ALL_KINDS

    artwork = kinds["artwork"]
    assert artwork["label"] == "Opera" and artwork["label_plural"] == "Opere"
    assert artwork["name_label"] == "Titolo"
    assert artwork["has_detail_table"] is True
    fields = {field["name"]: field for field in artwork["fields"]}
    assert fields["name"]["required"] is True
    assert fields["artist_id"]["type"] == "ref" and fields["artist_id"]["ref_kind"] == "artist"
    assert fields["object_type"]["type"] == "select"
    assert "dipinto" in fields["object_type"]["options"]
    assert fields["bibliography"]["section"] == "documented"
    assert fields["stylistic_analysis"]["section"] == "interpretation"
    assert fields["interpretation"]["section"] == "interpretation"

    artist_fields = {field["name"] for field in kinds["artist"]["fields"]}
    assert {"date_label", "date_start", "date_end"}.isdisjoint(artist_fields)
    assert {"name", "summary", "sort_name", "birth_year", "death_year"} <= artist_fields
    assert kinds["artist"]["hidden_common"] == ["date_label", "date_start", "date_end"]

    movement_fields = {field["name"] for field in kinds["movement"]["fields"]}
    assert movement_fields == {
        "name",
        "summary",
        "date_label",
        "date_start",
        "date_end",
        "description",
        "interpretation",
    }
    assert kinds["museum"]["has_detail_table"] is True
    assert kinds["concept"]["has_detail_table"] is False

    relations = {rel["name"]: rel for rel in body["relation_types"]}
    assert relations["influenced"]["inverse"] == "influenced_by"
    assert relations["influenced"]["symmetric"] is False
    assert relations["related_to"]["symmetric"] is True
    assert relations["teacher_of"]["source_kinds"] == ["artist"]
    assert relations["teacher_of"]["target_kinds"] == ["artist"]

    assert set(body["assertion_statuses"]) == {
        "documented",
        "attributed",
        "hypothesis",
        "interpretation",
    }
    assert set(body["reliability_levels"]) == {"high", "medium", "low"}
    assert "museum_catalog" in body["source_types"]


# --- schermata iniziale --------------------------------------------------------------


def test_home_is_empty_on_a_new_archive(client):
    body = client.get("/api/home").json()
    assert body["latest_works"] == []
    assert body["latest_visits"] == []
    assert body["counts"] == {
        "entities": 0,
        "by_kind": {},
        "photos": 0,
        "relations": 0,
        "sources": 0,
        "collections": 0,
        "visits": 0,
    }


def test_home_shows_latest_works_and_visits(client, new_entity, jpeg):
    from .helpers import upload_photo

    works = [new_entity("artwork", {"name": f"Opera {n:02d}"}) for n in range(1, 11)]
    new_entity("artist", {"name": "Autore"})
    museum = new_entity("museum", {"name": "Galleria"})

    for day in range(1, 7):
        response = client.post(
            "/api/visits",
            json={
                "museum_id": museum["id"],
                "visit_date": f"2026-01-{day:02d}",
                "items": [{"entity_id": works[day - 1]["id"]}],
            },
        )
        assert response.status_code == 201, response.text
    visit_id = client.get("/api/visits").json()["items"][0]["id"]
    assert upload_photo(client, jpeg(), visit_id=visit_id).status_code == 201

    body = client.get("/api/home").json()
    assert len(body["latest_works"]) == 8
    assert {work["name"] for work in body["latest_works"]} == {f"Opera {n:02d}" for n in range(3, 11)}
    assert all(work["kind"] == "artwork" for work in body["latest_works"])

    assert [visit["visit_date"] for visit in body["latest_visits"]] == [
        "2026-01-06",
        "2026-01-05",
        "2026-01-04",
        "2026-01-03",
        "2026-01-02",
    ]
    assert all(visit["item_count"] == 1 for visit in body["latest_visits"])
    assert body["latest_visits"][0]["photo_id"] is not None
    assert body["latest_visits"][0]["museum_name"] == "Galleria"
    assert body["latest_visits"][-1]["photo_id"] is None

    counts = body["counts"]
    assert counts["entities"] == 12
    assert counts["by_kind"] == {"artwork": 10, "artist": 1, "museum": 1}
    assert counts["photos"] == 1
    assert counts["visits"] == 6


# --- informazioni tecniche -----------------------------------------------------------


def test_system_info(client):
    body = client.get("/api/system/info").json()
    assert body["app"] == "ARTESIA" and body["version"]
    assert body["database"]["engine"] == "sqlite"
    assert body["database"]["path"].endswith("artesia.sqlite3")
    assert body["database"]["size_bytes"] > 0
    assert body["database"]["schema"]
    assert body["photos"] == {"count": 0, "size_bytes": 0}
    assert body["server"] == {"host": "127.0.0.1", "port": 8000, "exposed_on_network": False}
    assert body["frontend_built"] is False
    assert body["max_upload_mb"] == 25


def test_request_info(client):
    body = client.get("/api/system/request-info").json()
    assert body == {
        "client_ip": "testclient",
        "host": "testserver",
        "origin": None,
        "scheme": "http",
    }


def test_openapi_is_available_but_docs_are_not(client):
    response = client.get("/api/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/api/entities" in paths and "/api/photos" in paths
    assert len(paths) >= 45
    docs = client.get("/docs")
    assert docs.status_code == 503  # senza interfaccia compilata risponde la pagina di istruzioni
    assert "swagger" not in docs.text.lower()


# --- sicurezza HTTP ------------------------------------------------------------------


def test_security_headers_on_every_response(client):
    for path in ("/api/health", "/api/does-not-exist", "/"):
        response = client.get(path)
        assert response.headers["X-Content-Type-Options"] == "nosniff", path
        assert response.headers["X-Frame-Options"] == "DENY", path
        assert response.headers["Referrer-Policy"] == "same-origin", path
        csp = response.headers["Content-Security-Policy"]
        assert "default-src 'self'" in csp
        assert "frame-ancestors 'none'" in csp
        assert "object-src 'none'" in csp


def test_unknown_api_path_returns_the_error_envelope(client):
    assert_error(client.get("/api/does-not-exist"), 404, "not_found")
    assert_error(client.get("/api"), 404, "not_found")
    assert_error(client.get("/api/entities/999999"), 404, "entity_not_found")


def test_method_not_allowed(client):
    assert_error(client.post("/api/health"), 405, "method_not_allowed")
    assert_error(client.delete("/api/kinds"), 405, "method_not_allowed")


def test_validation_errors_use_the_error_envelope(client):
    error = assert_error(client.post("/api/entities", json={}), 422, "validation_error")
    assert isinstance(error["details"], list) and error["details"]
    assert {"location", "message"} <= set(error["details"][0])

    assert_error(
        client.post("/api/entities", json={"kind": "artwork", "data": {"name": "X"}, "extra": 1}),
        422,
        "validation_error",
    )
    assert_error(client.get("/api/entities?limit=0"), 422, "validation_error")
    assert_error(client.get("/api/entities?limit=101"), 422, "validation_error")
    assert_error(client.get("/api/entities?offset=-1"), 422, "validation_error")


def test_restoring_blocks_the_api(client):
    client.app.state.restoring = True
    try:
        assert_error(client.get("/api/health"), 503, "maintenance")
        assert_error(client.get("/api/entities"), 503, "maintenance")
    finally:
        client.app.state.restoring = False
    assert client.get("/api/health").status_code == 200


# --- interfaccia compilata -----------------------------------------------------------


def test_frontend_not_built(client):
    response = client.get("/")
    assert response.status_code == 503
    assert response.headers["content-type"].startswith("text/html")
    assert "npm run build" in response.text
    assert client.get("/archivio/12").status_code == 503
    assert client.get("/api/health").status_code == 200


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    folder = tmp_path / "dist"
    (folder / "assets").mkdir(parents=True)
    (folder / "index.html").write_text(
        '<!doctype html><html lang="it"><title>ARTESIA</title><div id="root"></div></html>',
        encoding="utf-8",
    )
    (folder / "assets" / "app.js").write_text("console.log('artesia');", encoding="utf-8")
    (folder / "manifest.webmanifest").write_text('{"name": "ARTESIA"}', encoding="utf-8")
    (folder / "icon.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"></svg>', encoding="utf-8")
    (tmp_path / "secret.txt").write_text("SEGRETO", encoding="utf-8")
    return folder


def test_spa_index_and_fallback(make_client, dist):
    client = make_client(frontend_dist=dist)
    index = client.get("/")
    assert index.status_code == 200
    assert index.headers["content-type"].startswith("text/html")
    assert index.headers["Cache-Control"] == "no-cache"
    assert 'id="root"' in index.text

    for path in ("/archivio", "/opere/12", "/collezioni/3?tab=1", "/assets/missing.js"):
        response = client.get(path)
        assert response.status_code == 200, path
        assert 'id="root"' in response.text, path


def test_spa_static_files(make_client, dist):
    client = make_client(frontend_dist=dist)
    script = client.get("/assets/app.js")
    assert script.status_code == 200
    assert script.headers["content-type"].startswith("text/javascript")
    assert script.headers["Cache-Control"] == "public, max-age=31536000, immutable"
    assert "artesia" in script.text

    manifest = client.get("/manifest.webmanifest")
    assert manifest.headers["content-type"] == "application/manifest+json"
    assert manifest.headers["Cache-Control"] == "no-cache"

    icon = client.get("/icon.svg")
    assert icon.headers["content-type"] == "image/svg+xml"


def test_spa_never_serves_files_outside_dist(make_client, dist):
    client = make_client(frontend_dist=dist)
    for path in (
        "/..%2fsecret.txt",
        "/assets/..%2f..%2fsecret.txt",
        "/..%5csecret.txt",
        "/C:/Windows/win.ini",
        "/%2e%2e/secret.txt",
    ):
        response = client.get(path)
        assert response.status_code == 200, path
        assert "SEGRETO" not in response.text, path
        assert 'id="root"' in response.text, path


def test_api_errors_are_not_replaced_by_the_spa(make_client, dist):
    client = make_client(frontend_dist=dist)
    assert_error(client.get("/api/does-not-exist"), 404, "not_found")
    assert client.get("/api/system/info").json()["frontend_built"] is True
