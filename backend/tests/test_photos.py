"""Prove delle immagini: caricamento, varianti, didascalie, eliminazione."""

from __future__ import annotations

import hashlib
import io

from PIL import Image

from .helpers import assert_error, photo_dir, ppm_bytes, upload_photo


def _open(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data))


def _near(pixel: tuple[int, ...], expected: tuple[int, ...], tolerance: int = 10) -> bool:
    return all(abs(a - b) <= tolerance for a, b in zip(pixel, expected, strict=True))


# --- caricamento ----------------------------------------------------------------------


def test_upload_to_an_entity(client, new_entity, jpeg):
    work = new_entity("artwork", {"name": "Opera"})
    data = jpeg()
    response = upload_photo(
        client,
        data,
        entity_id=work["id"],
        caption="  Didascalia  ",
        credit=" © autore ",
        license=" CC BY 4.0 ",
    )
    assert response.status_code == 201, response.text
    photo = response.json()

    assert set(photo) == {
        "id",
        "uid",
        "entity_id",
        "visit_id",
        "original_filename",
        "mime_type",
        "width",
        "height",
        "size_bytes",
        "sha256",
        "caption",
        "credit",
        "license",
        "is_primary",
        "taken_at",
        "created_at",
        "urls",
    }
    assert isinstance(photo["id"], int) and photo["id"] > 0
    assert isinstance(photo["uid"], str) and len(photo["uid"]) == 32
    assert photo["entity_id"] == work["id"] and photo["visit_id"] is None
    assert photo["original_filename"] == "foto.jpg"
    assert photo["mime_type"] == "image/jpeg"
    assert (photo["width"], photo["height"]) == (1200, 900)
    assert photo["size_bytes"] == len(data)
    assert photo["sha256"] == hashlib.sha256(data).hexdigest()
    assert photo["caption"] == "Didascalia"
    assert photo["credit"] == "© autore"
    assert photo["license"] == "CC BY 4.0"
    assert photo["is_primary"] is False
    assert photo["taken_at"] is None
    assert photo["created_at"].endswith("Z")
    assert photo["urls"] == {
        "thumb": f"/api/photos/{photo['id']}/image?variant=thumb",
        "large": f"/api/photos/{photo['id']}/image?variant=large",
        "original": f"/api/photos/{photo['id']}/image?variant=original",
    }

    # la scheda dell'opera elenca la foto
    assert [p["id"] for p in client.get(f"/api/entities/{work['id']}").json()["photos"]] == [photo["id"]]

    # su disco: l'originale intatto e le due varianti senza metadati
    directory = photo_dir(client, photo["id"])
    assert {p.name for p in directory.iterdir()} == {"original.jpg", "large.jpg", "thumb.jpg"}
    assert (directory / "original.jpg").read_bytes() == data

    large = Image.open(directory / "large.jpg")
    thumb = Image.open(directory / "thumb.jpg")
    assert large.size == (1200, 900)  # già entro i 1800 px
    assert thumb.size == (480, 360)
    assert large.format == "JPEG" and thumb.format == "JPEG"
    for variant in (large, thumb):
        assert not variant.getexif()
        assert "exif" not in variant.info


def test_upload_keeps_exif_date_and_orientation(client, new_entity, jpeg):
    work = new_entity("artwork", {"name": "Opera"})
    data = jpeg(exif_datetime="2026:03:04 05:06:07", orientation=6)
    photo = upload_photo(client, data, entity_id=work["id"]).json()

    # la data di scatto è quella dell'EXIF, letta come ora locale senza fuso
    assert photo["taken_at"] == "2026-03-04T05:06:07Z"
    # l'orientamento è applicato: 1200×900 ruotata di 90° diventa 900×1200
    assert (photo["width"], photo["height"]) == (900, 1200)
    directory = photo_dir(client, photo["id"])
    assert Image.open(directory / "large.jpg").size == (900, 1200)
    assert Image.open(directory / "thumb.jpg").size == (360, 480)
    # l'originale conserva l'EXIF così com'è
    assert (directory / "original.jpg").read_bytes() == data


def test_upload_png_composites_transparency_on_white(client, new_entity, png):
    work = new_entity("artwork", {"name": "Opera"})
    photo = upload_photo(
        client, png(), filename="logo.png", content_type="image/png", entity_id=work["id"]
    ).json()
    assert photo["mime_type"] == "image/png"
    assert (photo["width"], photo["height"]) == (400, 300)

    directory = photo_dir(client, photo["id"])
    assert {p.name for p in directory.iterdir()} == {"original.png", "large.jpg", "thumb.jpg"}
    assert Image.open(directory / "original.png").mode == "RGBA"

    large = Image.open(directory / "large.jpg").convert("RGB")
    assert large.size == (400, 300)
    assert _near(large.getpixel((10, 10)), (255, 255, 255))  # sfondo trasparente → bianco
    assert _near(large.getpixel((200, 150)), (200, 30, 30))  # rettangolo opaco


def test_upload_to_a_visit(client, jpeg):
    visit = client.post(
        "/api/visits", json={"museum_name": "Galleria", "visit_date": "2026-01-10"}
    ).json()
    photo = upload_photo(client, jpeg(), visit_id=visit["id"]).json()
    assert photo["visit_id"] == visit["id"] and photo["entity_id"] is None
    assert [p["id"] for p in client.get(f"/api/visits/{visit['id']}").json()["photos"]] == [photo["id"]]


def test_upload_errors(client, new_entity, jpeg):
    work = new_entity("artwork", {"name": "Opera"})

    # file assente o campo non numerico: errore di validazione del contratto
    assert_error(client.post("/api/photos", data={"entity_id": work["id"]}), 422, "validation_error")
    assert_error(
        client.post(
            "/api/photos",
            files={"file": ("foto.jpg", jpeg(), "image/jpeg")},
            data={"entity_id": "abc"},
        ),
        422,
        "validation_error",
    )
    # né opera né visita
    assert_error(
        client.post("/api/photos", files={"file": ("foto.jpg", jpeg(), "image/jpeg")}),
        422,
        "missing_target",
    )
    assert_error(upload_photo(client, jpeg(), entity_id=999999), 404, "entity_not_found")
    assert_error(upload_photo(client, jpeg(), visit_id=999999), 404, "visit_not_found")
    assert_error(upload_photo(client, b"", entity_id=work["id"]), 400, "empty_file")
    assert_error(
        upload_photo(
            client,
            ppm_bytes(),
            filename="foto.ppm",
            content_type="image/x-portable-pixmap",
            entity_id=work["id"],
        ),
        415,
        "unsupported_image",
    )
    assert_error(
        upload_photo(client, b"questo non e' un'immagine" * 40, entity_id=work["id"]),
        400,
        "invalid_image",
    )

    # nessun tentativo fallito lascia tracce nel database o su disco
    assert client.get("/api/photos").json() == {"items": []}
    assert list(client.app.state.settings.photos_dir.iterdir()) == []


def test_size_limits(make_client, jpeg):
    small = make_client(max_upload_mb=1)
    work = small.post("/api/entities", json={"kind": "artwork", "data": {"name": "Opera"}}).json()

    # oltre il limite del file ma entro quello del corpo della richiesta (1 MB + 1 MB)
    padding = b"\0" * int(1.5 * 1024 * 1024)
    assert_error(
        upload_photo(small, jpeg() + padding, entity_id=work["id"]), 413, "file_too_large"
    )
    # un file normale passa
    assert upload_photo(small, jpeg(), entity_id=work["id"]).status_code == 201
    # oltre il limite del corpo: rifiutato senza leggere il file
    assert_error(
        upload_photo(small, jpeg() + b"\0" * (3 * 1024 * 1024), entity_id=work["id"]),
        413,
        "payload_too_large",
    )
    assert len(small.get("/api/photos").json()["items"]) == 1


# --- elenco e lettura -----------------------------------------------------------------


def test_listing_filters_and_orders(client, new_entity, jpeg):
    first_work = new_entity("artwork", {"name": "Prima"})
    second_work = new_entity("artwork", {"name": "Seconda"})
    visit = client.post(
        "/api/visits", json={"museum_name": "Galleria", "visit_date": "2026-01-10"}
    ).json()

    first = upload_photo(client, jpeg(color=(1, 2, 3)), entity_id=first_work["id"]).json()
    second = upload_photo(client, jpeg(color=(4, 5, 6)), entity_id=first_work["id"]).json()
    other = upload_photo(client, jpeg(color=(7, 8, 9)), entity_id=second_work["id"]).json()
    of_visit = upload_photo(client, jpeg(color=(10, 11, 12)), visit_id=visit["id"]).json()

    def ids(**params) -> list[int]:
        response = client.get("/api/photos", params=params)
        assert response.status_code == 200, response.text
        return [p["id"] for p in response.json()["items"]]

    assert ids() == [first["id"], second["id"], other["id"], of_visit["id"]]
    assert ids(entity_id=first_work["id"]) == [first["id"], second["id"]]
    assert ids(entity_id=second_work["id"]) == [other["id"]]
    assert ids(visit_id=visit["id"]) == [of_visit["id"]]
    assert ids(entity_id=999999) == []

    # l'immagine principale viene prima delle altre
    assert client.patch(f"/api/photos/{second['id']}", json={"is_primary": True}).status_code == 200
    assert ids(entity_id=first_work["id"]) == [second["id"], first["id"]]
    assert ids() == [second["id"], first["id"], other["id"], of_visit["id"]]


def test_get_photo(client, new_entity, jpeg):
    work = new_entity("artwork", {"name": "Opera"})
    created = upload_photo(client, jpeg(), entity_id=work["id"])
    assert client.get(f"/api/photos/{created.json()['id']}").json() == created.json()
    assert_error(client.get("/api/photos/999999"), 404, "photo_not_found")


def test_image_variants(client, new_entity, jpeg):
    work = new_entity("artwork", {"name": "Opera"})
    data = jpeg()
    photo = upload_photo(client, data, entity_id=work["id"]).json()

    thumb = client.get(photo["urls"]["thumb"])
    assert thumb.status_code == 200
    assert thumb.headers["content-type"] == "image/jpeg"
    assert thumb.headers["etag"] == f'"{photo["sha256"][:20]}-thumb"'
    assert thumb.headers["cache-control"] == "private, max-age=86400"
    assert _open(thumb.content).size == (480, 360)

    large = client.get(photo["urls"]["large"])
    assert large.status_code == 200
    assert large.headers["etag"] == f'"{photo["sha256"][:20]}-large"'
    assert _open(large.content).size == (1200, 900)
    # senza parametro si serve la variante grande
    assert client.get(f"/api/photos/{photo['id']}/image").content == large.content

    original = client.get(photo["urls"]["original"])
    assert original.status_code == 200
    assert original.headers["content-type"] == "image/jpeg"
    assert original.content == data

    # la copia in cache non viene rispedita
    cached = client.get(photo["urls"]["thumb"], headers={"If-None-Match": thumb.headers["etag"]})
    assert cached.status_code == 304
    assert cached.content == b""
    assert cached.headers["etag"] == thumb.headers["etag"]
    stale = client.get(photo["urls"]["thumb"], headers={"If-None-Match": '"altro"'})
    assert stale.status_code == 200

    assert_error(client.get(f"/api/photos/{photo['id']}/image?variant=medio"), 404, "unknown_variant")
    assert_error(client.get("/api/photos/999999/image"), 404, "photo_not_found")

    # se il file manca su disco la risposta è un errore, non una pagina vuota
    (photo_dir(client, photo["id"]) / "large.jpg").unlink()
    assert_error(client.get(photo["urls"]["large"]), 404, "image_missing")
    assert client.get(photo["urls"]["thumb"]).status_code == 200


def test_original_keeps_its_media_type(client, new_entity, png):
    work = new_entity("artwork", {"name": "Opera"})
    data = png()
    photo = upload_photo(
        client, data, filename="logo.png", content_type="image/png", entity_id=work["id"]
    ).json()
    original = client.get(photo["urls"]["original"])
    assert original.headers["content-type"] == "image/png"
    assert original.content == data
    assert client.get(photo["urls"]["large"]).headers["content-type"] == "image/jpeg"


def test_download(client, new_entity, jpeg):
    work = new_entity("artwork", {"name": "Opera"})
    data = jpeg()
    photo = upload_photo(client, data, entity_id=work["id"], filename="foto.jpg").json()
    response = client.get(f"/api/photos/{photo['id']}/download")
    assert response.status_code == 200
    assert response.content == data
    assert response.headers["content-type"] == "image/jpeg"
    assert response.headers["content-disposition"] == 'attachment; filename="foto.jpg"'

    # senza nome del file si usa l'identificatore stabile
    # httpx omette del tutto `filename` quando è vuoto, e il server riceverebbe un campo di testo:
    # il corpo multipart va quindi scritto a mano
    boundary = "prova-artesia"
    head = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="entity_id"\r\n\r\n{work["id"]}\r\n'
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename=""\r\n'
        "Content-Type: image/jpeg\r\n\r\n"
    )
    anonymous = client.post(
        "/api/photos",
        content=head.encode() + data + f"\r\n--{boundary}--\r\n".encode(),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    ).json()
    assert anonymous["original_filename"] is None
    other = client.get(f"/api/photos/{anonymous['id']}/download")
    assert other.headers["content-disposition"] == (
        f'attachment; filename="artesia-{anonymous["uid"]}.jpg"'
    )

    assert_error(client.get("/api/photos/999999/download"), 404, "photo_not_found")
    (photo_dir(client, photo["id"]) / "original.jpg").unlink()
    assert_error(client.get(f"/api/photos/{photo['id']}/download"), 404, "image_missing")


# --- modifica -------------------------------------------------------------------------


def test_update_metadata(client, new_entity, jpeg):
    work = new_entity("artwork", {"name": "Opera"})
    photo = upload_photo(
        client,
        jpeg(),
        entity_id=work["id"],
        caption="Vecchia",
        credit="Credito",
        license="Licenza",
    ).json()
    url = f"/api/photos/{photo['id']}"

    # solo i campi inviati cambiano
    updated = client.patch(url, json={"caption": "  Nuova didascalia  "})
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["caption"] == "Nuova didascalia"
    assert body["credit"] == "Credito" and body["license"] == "Licenza"
    assert body["is_primary"] is False
    assert body["id"] == photo["id"] and body["sha256"] == photo["sha256"]

    # i valori vuoti diventano assenti
    cleared = client.patch(url, json={"credit": "   ", "license": None, "caption": ""}).json()
    assert cleared["caption"] is None and cleared["credit"] is None and cleared["license"] is None

    # i crediti e le licenze hanno un limite di lunghezza
    long = client.patch(url, json={"credit": "c" * 300, "license": "l" * 200}).json()
    assert len(long["credit"]) == 255 and len(long["license"]) == 120

    # un corpo vuoto non cambia nulla
    unchanged = client.patch(url, json={}).json()
    assert unchanged == long

    assert_error(client.patch(url, json={"entity_id": 5}), 422, "validation_error")
    assert_error(client.patch(url, json={"is_primary": "forse"}), 422, "validation_error")
    assert_error(client.patch("/api/photos/999999", json={"caption": "x"}), 404, "photo_not_found")
    assert client.get(url).json() == long


def test_primary_photo(client, new_entity, jpeg):
    work = new_entity("artwork", {"name": "Opera"})
    visit = client.post(
        "/api/visits", json={"museum_name": "Galleria", "visit_date": "2026-01-10"}
    ).json()
    first = upload_photo(client, jpeg(color=(1, 2, 3)), entity_id=work["id"]).json()
    second = upload_photo(client, jpeg(color=(4, 5, 6)), entity_id=work["id"]).json()
    third = upload_photo(client, jpeg(color=(7, 8, 9)), entity_id=work["id"]).json()

    def flags() -> dict[int, bool]:
        items = client.get("/api/photos", params={"entity_id": work["id"]}).json()["items"]
        return {p["id"]: p["is_primary"] for p in items}

    assert flags() == {first["id"]: False, second["id"]: False, third["id"]: False}

    assert client.patch(f"/api/photos/{second['id']}", json={"is_primary": True}).json()["is_primary"]
    assert flags() == {first["id"]: False, second["id"]: True, third["id"]: False}

    # null non cambia nulla, false toglie il primato
    assert (
        client.patch(f"/api/photos/{first['id']}", json={"is_primary": None}).json()["is_primary"]
        is False
    )
    assert flags() == {first["id"]: False, second["id"]: True, third["id"]: False}
    assert (
        client.patch(f"/api/photos/{second['id']}", json={"is_primary": False}).json()["is_primary"]
        is False
    )
    assert not any(flags().values())

    # il caricamento con is_primary=true sostituisce la principale
    fourth = upload_photo(
        client, jpeg(color=(10, 11, 12)), entity_id=work["id"], is_primary=True
    ).json()
    assert fourth["is_primary"] is True
    assert flags() == {
        first["id"]: False,
        second["id"]: False,
        third["id"]: False,
        fourth["id"]: True,
    }

    # la foto di una visita non può essere principale e non tocca quelle delle opere
    of_visit = upload_photo(
        client, jpeg(color=(13, 14, 15)), visit_id=visit["id"], is_primary=True
    ).json()
    assert of_visit["is_primary"] is False
    patched = client.patch(f"/api/photos/{of_visit['id']}", json={"is_primary": True}).json()
    assert patched["is_primary"] is False
    assert flags()[fourth["id"]] is True


# --- eliminazione ---------------------------------------------------------------------


def test_delete_photo(client, new_entity, jpeg):
    work = new_entity("artwork", {"name": "Opera"})
    photo = upload_photo(client, jpeg(), entity_id=work["id"]).json()
    directory = photo_dir(client, photo["id"])
    assert directory.is_dir()

    assert client.delete(f"/api/photos/{photo['id']}").status_code == 204
    assert not directory.exists()
    assert_error(client.get(f"/api/photos/{photo['id']}"), 404, "photo_not_found")
    assert_error(client.delete(f"/api/photos/{photo['id']}"), 404, "photo_not_found")
    assert client.get(f"/api/entities/{work['id']}").json()["photos"] == []
    assert client.get("/api/photos").json() == {"items": []}


def test_deleting_the_entity_removes_the_files(client, new_entity, jpeg):
    work = new_entity("artwork", {"name": "Opera"})
    photo = upload_photo(client, jpeg(), entity_id=work["id"]).json()
    assert photo_dir(client, photo["id"]).is_dir()

    assert client.delete(f"/api/entities/{work['id']}").status_code == 204
    assert not photo_dir(client, photo["id"]).exists()
    assert client.get("/api/photos").json() == {"items": []}
