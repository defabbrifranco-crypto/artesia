"""Funzioni di supporto per le prove: immagini di prova, caricamenti, verifica degli errori."""

from __future__ import annotations

import io

from PIL import Image


def assert_error(response, status: int, code: str) -> dict:
    """Verifica che la risposta sia un errore dell'API nel formato previsto."""
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"}, body
    error = body["error"]
    assert error["code"] == code, error
    assert isinstance(error.get("message"), str) and error["message"]
    return error


def jpeg_bytes(
    size: tuple[int, int] = (1200, 900),
    color: tuple[int, int, int] = (120, 60, 30),
    exif_datetime: str | None = None,
    orientation: int | None = None,
) -> bytes:
    """Immagine JPEG di prova, eventualmente con data di scatto e orientamento EXIF."""
    image = Image.new("RGB", size, color)
    exif = image.getexif()
    if exif_datetime:
        exif[0x0132] = exif_datetime  # DateTime
    if orientation:
        exif[0x0112] = orientation
    buffer = io.BytesIO()
    if exif_datetime or orientation:
        image.save(buffer, "JPEG", quality=90, exif=exif.tobytes())
    else:
        image.save(buffer, "JPEG", quality=90)
    return buffer.getvalue()


def png_bytes(size: tuple[int, int] = (400, 300)) -> bytes:
    """Immagine PNG con lo sfondo trasparente e un rettangolo opaco al centro."""
    image = Image.new("RGBA", size, (0, 0, 0, 0))
    image.paste((200, 30, 30, 255), (100, 50, 300, 250))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def ppm_bytes(size: tuple[int, int] = (10, 10)) -> bytes:
    """Immagine in un formato non supportato dall'applicazione."""
    buffer = io.BytesIO()
    Image.new("RGB", size).save(buffer, "PPM")
    return buffer.getvalue()


def _form_value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def upload_photo(
    client,
    data: bytes,
    *,
    filename: str = "foto.jpg",
    content_type: str = "image/jpeg",
    **fields,
):
    """Carica un'immagine sull'API con i campi indicati (entity_id, visit_id, is_primary…)."""
    form = {key: _form_value(value) for key, value in fields.items()}
    return client.post("/api/photos", files={"file": (filename, data, content_type)}, data=form)


def photo_dir(client, photo_id: int):
    """Cartella su disco di un'immagine."""
    return client.app.state.settings.photos_dir / f"{photo_id:06d}"
