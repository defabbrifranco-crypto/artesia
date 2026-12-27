"""Rotte delle immagini: caricamento, varianti, didascalie."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..config import Settings
from ..errors import ApiError
from ..models import Photo, Visit
from ..schemas import PhotoUpdate
from ..services.entities import get_entity, list_photos, photo_dict
from ..storage import VARIANT_NAMES, delete_photo_files, photo_path, save_photo
from .deps import get_session, get_settings

router = APIRouter(prefix="/api/photos", tags=["photos"])


def _clean(value: str | None, limit: int | None = None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    return text[:limit] if limit else text


def _get_photo(session: Session, photo_id: int) -> Photo:
    photo = session.get(Photo, photo_id)
    if photo is None:
        raise ApiError(404, "photo_not_found", "Immagine non trovata.")
    return photo


@router.get("", summary="Elenco delle immagini")
def photos(
    entity_id: int | None = None,
    visit_id: int | None = None,
    session: Session = Depends(get_session),
) -> dict:
    return {"items": list_photos(session, entity_id=entity_id, visit_id=visit_id)}


@router.post("", status_code=201, summary="Carica un'immagine")
def upload(
    file: UploadFile = File(...),
    entity_id: int | None = Form(None),
    visit_id: int | None = Form(None),
    caption: str | None = Form(None),
    credit: str | None = Form(None),
    license: str | None = Form(None),
    is_primary: bool = Form(False),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict:
    if entity_id is None and visit_id is None:
        raise ApiError(
            422, "missing_target", "Indica l'opera o la visita a cui appartiene l'immagine."
        )
    if entity_id is not None:
        get_entity(session, entity_id)
    if visit_id is not None and session.get(Visit, visit_id) is None:
        raise ApiError(404, "visit_not_found", "Visita non trovata.")
    photo = save_photo(
        session,
        settings,
        file.file,
        file.filename,
        entity_id=entity_id,
        visit_id=visit_id,
        caption=_clean(caption),
        credit=_clean(credit, 255),
        license=_clean(license, 120),
        is_primary=is_primary,
    )
    return photo_dict(photo)


@router.get("/{photo_id}", summary="Dati di un'immagine")
def get_photo(photo_id: int, session: Session = Depends(get_session)) -> dict:
    return photo_dict(_get_photo(session, photo_id))


@router.get("/{photo_id}/image", summary="File di un'immagine")
def image(
    photo_id: int,
    request: Request,
    variant: str = Query("large", description="thumb, large oppure original"),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    photo = _get_photo(session, photo_id)
    if variant not in VARIANT_NAMES:
        raise ApiError(404, "unknown_variant", f"Variante sconosciuta: {variant}")
    path = photo_path(settings, photo, variant)
    if not path.is_file():
        raise ApiError(404, "image_missing", "Il file dell'immagine non è presente su disco.")
    etag = f'"{photo.sha256[:20]}-{variant}"'
    headers = {"ETag": etag, "Cache-Control": "private, max-age=86400"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return FileResponse(
        path,
        media_type=photo.mime_type if variant == "original" else "image/jpeg",
        headers=headers,
    )


@router.patch("/{photo_id}", summary="Modifica didascalia, credito, licenza o immagine principale")
def update_photo(
    photo_id: int, payload: PhotoUpdate, session: Session = Depends(get_session)
) -> dict:
    photo = _get_photo(session, photo_id)
    data = payload.model_dump(exclude_unset=True)
    if "caption" in data:
        photo.caption = _clean(data["caption"])
    if "credit" in data:
        photo.credit = _clean(data["credit"], 255)
    if "license" in data:
        photo.license = _clean(data["license"], 120)
    if data.get("is_primary") and photo.entity_id is not None:
        session.execute(
            update(Photo)
            .where(Photo.entity_id == photo.entity_id, Photo.id != photo.id)
            .values(is_primary=False)
        )
        photo.is_primary = True
    elif data.get("is_primary") is False:
        photo.is_primary = False
    session.commit()
    return photo_dict(photo)


@router.delete("/{photo_id}", status_code=204, summary="Elimina un'immagine")
def delete_photo(
    photo_id: int,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    photo = _get_photo(session, photo_id)
    session.delete(photo)
    session.commit()
    delete_photo_files(settings, photo_id)
    return Response(status_code=204)


@router.get("/{photo_id}/download", summary="Scarica l'originale")
def download(
    photo_id: int,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    photo = _get_photo(session, photo_id)
    path = photo_path(settings, photo, "original")
    if not path.is_file():
        raise ApiError(404, "image_missing", "Il file dell'immagine non è presente su disco.")
    name = photo.original_filename or f"artesia-{photo.uid}{photo.stored_ext}"
    return FileResponse(path, media_type=photo.mime_type, filename=name)


# esportata per le prove: elenco degli identificativi delle immagini di un'opera
def photo_ids(session: Session, entity_id: int) -> list[int]:
    return list(session.scalars(select(Photo.id).where(Photo.entity_id == entity_id)))
