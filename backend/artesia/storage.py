"""Salvataggio delle immagini: file originale privato e varianti pubbliche senza metadati."""

from __future__ import annotations

import hashlib
import io
import shutil
import warnings
from datetime import datetime
from pathlib import Path
from typing import BinaryIO

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import update
from sqlalchemy.orm import Session

from .config import Settings
from .errors import ApiError
from .models import Photo

# formato Pillow -> (estensione, tipo MIME)
FORMATS = {
    "JPEG": (".jpg", "image/jpeg"),
    "PNG": (".png", "image/png"),
    "WEBP": (".webp", "image/webp"),
    "TIFF": (".tif", "image/tiff"),
    "BMP": (".bmp", "image/bmp"),
    "GIF": (".gif", "image/gif"),
}

# lato massimo, in pixel, di ciascuna variante
VARIANTS = {"large": 1800, "thumb": 480}
VARIANT_NAMES = ("thumb", "large", "original")


def photo_dir(settings: Settings, photo_id: int) -> Path:
    return settings.photos_dir / f"{photo_id:06d}"


def photo_path(settings: Settings, photo: Photo, variant: str) -> Path:
    """Percorso del file di una variante. Solleva un errore se la variante non esiste."""
    if variant == "original":
        return photo_dir(settings, photo.id) / f"original{photo.stored_ext}"
    if variant in VARIANTS:
        return photo_dir(settings, photo.id) / f"{variant}.jpg"
    raise ApiError(404, "unknown_variant", f"Variante sconosciuta: {variant}")


def delete_photo_files(settings: Settings, photo_id: int) -> None:
    shutil.rmtree(photo_dir(settings, photo_id), ignore_errors=True)


def _exif_datetime(img: Image.Image) -> datetime | None:
    """Data di scatto dall'EXIF, se presente e leggibile."""
    try:
        exif = img.getexif()
        raw = exif.get(0x9003) or exif.get(0x0132)  # DateTimeOriginal, DateTime
        if raw:
            return datetime.strptime(str(raw)[:19], "%Y:%m:%d %H:%M:%S")
    except (ValueError, TypeError, OSError, AttributeError):
        pass
    return None


def _to_rgb(img: Image.Image) -> Image.Image:
    """Converte in RGB, componendo la trasparenza su bianco."""
    if img.mode == "RGB":
        return img.copy()
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.split()[3])
        return background
    if img.mode in ("I;16", "I;16B", "I;16L", "I", "F"):
        return ImageOps.autocontrast(img.convert("L")).convert("RGB")
    return img.convert("RGB")


def _write_variant(rgb: Image.Image, path: Path, max_side: int) -> None:
    out = rgb.copy()
    out.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    out.save(path, "JPEG", quality=85, optimize=True, progressive=True)


def save_photo(
    session: Session,
    settings: Settings,
    stream: BinaryIO,
    filename: str | None,
    *,
    entity_id: int | None = None,
    visit_id: int | None = None,
    caption: str | None = None,
    credit: str | None = None,
    license: str | None = None,
    is_primary: bool = False,
    uid: str | None = None,
    taken_at: datetime | None = None,
    commit: bool = True,
) -> Photo:
    """Salva un'immagine: originale intatto e varianti senza metadati.

    Il file viene letto in memoria (entro il limite), validato con Pillow e scritto
    su disco solo dopo la validazione. L'originale è conservato senza modifiche e
    viene servito soltanto dall'API; le varianti sono prive di EXIF.
    """
    limit = settings.max_upload_mb * 1024 * 1024
    data = stream.read(limit + 1)
    if len(data) > limit:
        raise ApiError(
            413, "file_too_large", f"L'immagine supera il limite di {settings.max_upload_mb} MB."
        )
    if not data:
        raise ApiError(400, "empty_file", "Il file caricato è vuoto.")

    digest = hashlib.sha256(data).hexdigest()
    exif_taken_at = None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as img:
                fmt = img.format
                if fmt not in FORMATS:
                    raise ApiError(
                        415,
                        "unsupported_image",
                        "Formato non supportato. Sono accettati JPEG, PNG, WebP, TIFF, BMP e GIF.",
                    )
                img.load()
                exif_taken_at = _exif_datetime(img)
                transposed = ImageOps.exif_transpose(img)
                width, height = transposed.size
                rgb = _to_rgb(transposed)
    except ApiError:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise ApiError(400, "invalid_image", "Il file caricato non è un'immagine valida.") from exc

    ext, mime = FORMATS[fmt]
    if is_primary and entity_id is not None:
        session.execute(
            update(Photo).where(Photo.entity_id == entity_id).values(is_primary=False)
        )
    photo = Photo(
        entity_id=entity_id,
        visit_id=visit_id,
        original_filename=(filename or "")[:255] or None,
        stored_ext=ext,
        mime_type=mime,
        width=width,
        height=height,
        size_bytes=len(data),
        sha256=digest,
        caption=caption,
        credit=credit,
        license=license,
        is_primary=bool(is_primary and entity_id is not None),
        taken_at=exif_taken_at or taken_at,
    )
    if uid:
        photo.uid = uid
    session.add(photo)
    session.flush()

    directory = photo_dir(settings, photo.id)
    try:
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"original{ext}").write_bytes(data)
        for variant, max_side in VARIANTS.items():
            _write_variant(rgb, directory / f"{variant}.jpg", max_side)
    except OSError as exc:
        if commit:
            session.rollback()
        shutil.rmtree(directory, ignore_errors=True)
        raise ApiError(
            500, "storage_error", "Impossibile salvare l'immagine su disco."
        ) from exc

    if commit:
        session.commit()
    return photo
