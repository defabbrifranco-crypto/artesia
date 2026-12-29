"""Rotte dei dati: backup, ripristino, esportazione, importazione, indice di ricerca."""

from __future__ import annotations

import json
import shutil
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from ..config import Settings
from ..errors import ApiError
from ..services import system as system_service
from ..services.backup import create_backup, inspect_backup, restore_backup
from ..services.entities import rebuild_search_index
from ..services.export_import import DATA_ENTRY, export_archive, export_data, import_data
from .deps import get_session, get_settings

router = APIRouter(prefix="/api/system", tags=["data"])

MAX_BACKUP_BYTES = 2 * 1024 * 1024 * 1024  # 2 GB
MAX_IMPORT_BYTES = 256 * 1024 * 1024
CHUNK = 1024 * 1024


def _store_upload(file: UploadFile, target: Path, limit: int) -> Path:
    """Scrive il file caricato su disco, rispettando il limite di dimensione."""
    target.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    with target.open("wb") as out:
        while True:
            chunk = file.file.read(CHUNK)
            if not chunk:
                break
            size += len(chunk)
            if size > limit:
                out.close()
                target.unlink(missing_ok=True)
                raise ApiError(
                    413, "file_too_large", "Il file caricato supera la dimensione massima consentita."
                )
            out.write(chunk)
    if size == 0:
        target.unlink(missing_ok=True)
        raise ApiError(400, "empty_file", "Il file caricato è vuoto.")
    return target


def _run_restore(request: Request, settings: Settings, zip_path: Path) -> dict:
    """Ripristina un backup. Durante l'operazione le altre richieste ricevono un 503."""
    request.app.state.restoring = True
    try:
        return restore_backup(settings, request.app.state.engine, zip_path)
    finally:
        request.app.state.restoring = False


@router.get("/backups", summary="Backup presenti nella cartella dei dati")
def backups(settings: Settings = Depends(get_settings)) -> dict:
    return {"items": system_service.list_backups(settings)}


@router.post("/backup", status_code=201, summary="Crea un backup completo")
def make_backup(request: Request, settings: Settings = Depends(get_settings)) -> dict:
    path, manifest = create_backup(settings, request.app.state.engine)
    return {
        "name": path.name,
        "size_bytes": path.stat().st_size,
        "created_at": manifest["created_at"],
        "schema": manifest["schema"],
        "photos": manifest["photos"],
        "files": len(manifest["files"]),
    }


@router.get("/backups/{name}", summary="Scarica un backup")
def download_backup(name: str, settings: Settings = Depends(get_settings)):
    path = system_service.backup_path(settings, name)
    return FileResponse(path, media_type="application/zip", filename=path.name)


@router.post("/backups/{name}/inspect", summary="Controlla un backup senza ripristinarlo")
def inspect_existing(name: str, settings: Settings = Depends(get_settings)) -> dict:
    return inspect_backup(system_service.backup_path(settings, name))


@router.post("/backups/{name}/restore", summary="Ripristina un backup presente nella cartella dei dati")
def restore_existing(
    name: str, request: Request, settings: Settings = Depends(get_settings)
) -> dict:
    return _run_restore(request, settings, system_service.backup_path(settings, name))


@router.post("/restore", summary="Ripristina un backup caricato dal computer")
def restore_upload(
    request: Request,
    file: UploadFile = File(...),
    settings: Settings = Depends(get_settings),
) -> dict:
    if not settings.is_sqlite:
        raise ApiError(501, "backup_unsupported", "Il ripristino è disponibile solo con SQLite.")
    target = settings.tmp_dir / f"upload-{uuid.uuid4().hex}.zip"
    try:
        _store_upload(file, target, MAX_BACKUP_BYTES)
        inspect_backup(target)
        return _run_restore(request, settings, target)
    finally:
        target.unlink(missing_ok=True)


@router.get("/export", summary="Esporta i dati in JSON, oppure in ZIP con le immagini")
def export(
    kinds: str | None = Query(None, description="Tipi da esportare, separati da virgola"),
    photos: bool = Query(False, description="ZIP con le immagini ridotte, per il telefono"),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    selected = [k.strip() for k in kinds.split(",") if k.strip()] if kinds else None
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    if photos:
        target = settings.tmp_dir / f"export-{uuid.uuid4().hex}.zip"
        export_archive(session, settings, target, selected)
        return FileResponse(
            target,
            media_type="application/zip",
            filename=f"artesia-per-telefono-{stamp}.zip",
            background=BackgroundTask(target.unlink, missing_ok=True),
        )
    payload = export_data(session, selected)
    body = json.dumps(payload, ensure_ascii=False, default=str)
    return Response(
        content=body,
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="artesia-export-{stamp}.json"'
        },
    )


def _parse_export(data: bytes) -> dict:
    if len(data) > MAX_IMPORT_BYTES:
        raise ApiError(413, "file_too_large", "Il file supera la dimensione massima consentita.")
    try:
        return json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ApiError(422, "invalid_json", "Il file non contiene un JSON valido.") from exc


@router.post("/import", summary="Importa un'esportazione JSON o ZIP (anche dal telefono)")
def import_export(
    file: UploadFile = File(...),
    dry_run: bool = Form(False),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict:
    target = settings.tmp_dir / f"upload-{uuid.uuid4().hex}.import"
    try:
        _store_upload(file, target, MAX_BACKUP_BYTES)
        if not zipfile.is_zipfile(target):
            with target.open("rb") as handle:
                payload = _parse_export(handle.read(MAX_IMPORT_BYTES + 1))
            return import_data(session, settings, payload, dry_run=dry_run)
        try:
            with zipfile.ZipFile(target) as archive:
                sizes = {info.filename: info.file_size for info in archive.infolist()}
                if sizes.get(DATA_ENTRY, MAX_IMPORT_BYTES + 1) > MAX_IMPORT_BYTES:
                    raise ApiError(422, "invalid_export", "Il file non è un'esportazione di ARTESIA.")
                limit = settings.max_upload_mb * 1024 * 1024

                def read_file(name: str) -> bytes | None:
                    if not name.startswith("photos/") or sizes.get(name, limit + 1) > limit:
                        return None
                    return archive.read(name)

                payload = _parse_export(archive.read(DATA_ENTRY))
                return import_data(session, settings, payload, dry_run=dry_run, read_file=read_file)
        except zipfile.BadZipFile as exc:
            raise ApiError(422, "invalid_export", "Il file ZIP è danneggiato.") from exc
    finally:
        target.unlink(missing_ok=True)


@router.post("/reindex", summary="Ricostruisce l'indice di ricerca")
def reindex(session: Session = Depends(get_session)) -> dict:
    return {"entities": rebuild_search_index(session)}


@router.delete("/tmp", summary="Svuota i file temporanei rimasti")
def clear_tmp(settings: Settings = Depends(get_settings)) -> dict:
    """Rimuove i file temporanei non più in uso (per esempio upload interrotti)."""
    removed = 0
    if settings.tmp_dir.is_dir():
        for path in settings.tmp_dir.iterdir():
            if path.is_file():
                path.unlink(missing_ok=True)
                removed += 1
            elif path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
                removed += 1
    return {"removed": removed}
