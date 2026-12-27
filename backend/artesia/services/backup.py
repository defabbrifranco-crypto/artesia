"""Backup e ripristino completi: database, immagini e manifest con checksum.

Un backup è un file ZIP con `database.sqlite3` (copia coerente fatta con l'API di
backup di SQLite), le immagini sotto `photos/` e un `manifest.json` con dimensione
e SHA-256 di ogni file. Il ripristino verifica il manifest, crea un backup di
sicurezza dello stato corrente e poi sostituisce database e immagini.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import uuid
import zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path

from sqlalchemy import Engine

from ..config import Settings
from ..errors import ApiError
from ..models import utcnow
from ..serialization import iso

BACKUP_FORMAT = 1
DB_ENTRY = "database.sqlite3"
PHOTOS_PREFIX = "photos/"
MANIFEST = "manifest.json"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _is_safe_name(name: str) -> bool:
    if not name or name.startswith(("/", "\\")) or ":" in name or "\\" in name:
        return False
    parts = name.split("/")
    return all(parts) and ".." not in parts


def _read_only_uri(path: Path) -> str:
    return f"{path.resolve().as_uri()}?mode=ro"


def schema_revision(db_path: Path) -> str | None:
    """Versione dello schema registrata nelle migrazioni, se leggibile."""
    try:
        with closing(sqlite3.connect(_read_only_uri(db_path), uri=True)) as conn:
            row = conn.execute("SELECT version_num FROM alembic_version").fetchone()
            return row[0] if row else None
    except sqlite3.Error:
        return None


def _next_target(settings: Settings) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = settings.backups_dir / f"artesia-backup-{stamp}.zip"
    counter = 2
    while target.exists():
        target = settings.backups_dir / f"artesia-backup-{stamp}-{counter}.zip"
        counter += 1
    return target


def create_backup(settings: Settings, engine: Engine) -> tuple[Path, dict]:
    """Crea un backup completo e restituisce (percorso, manifest)."""
    if not settings.is_sqlite:
        raise ApiError(501, "backup_unsupported", "Il backup è disponibile solo con SQLite.")
    settings.ensure_dirs()
    target = _next_target(settings)
    tmp_db = settings.tmp_dir / f"backup-{uuid.uuid4().hex}.sqlite3"
    try:
        source = sqlite3.connect(str(settings.db_path))
        try:
            dest = sqlite3.connect(str(tmp_db))
            try:
                source.backup(dest)
            finally:
                dest.close()
        finally:
            source.close()

        files: list[tuple[str, Path]] = [(DB_ENTRY, tmp_db)]
        if settings.photos_dir.is_dir():
            for path in sorted(settings.photos_dir.rglob("*")):
                if path.is_file():
                    name = PHOTOS_PREFIX + path.relative_to(settings.photos_dir).as_posix()
                    files.append((name, path))

        manifest = {
            "app": "ARTESIA",
            "format": BACKUP_FORMAT,
            "created_at": iso(utcnow()),
            "schema": schema_revision(tmp_db),
            # ogni immagine ha una cartella con l'originale e le miniature: si contano le cartelle
            "photos": len({path.parent for name, path in files if name.startswith(PHOTOS_PREFIX)}),
            "files": [
                {"path": name, "size": path.stat().st_size, "sha256": _sha256_file(path)}
                for name, path in files
            ],
        }
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, path in files:
                archive.write(path, name)
            archive.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2))
    except (OSError, sqlite3.Error) as exc:
        target.unlink(missing_ok=True)
        raise ApiError(500, "backup_failed", f"Backup non riuscito: {exc}") from exc
    finally:
        tmp_db.unlink(missing_ok=True)
    return target, manifest


def _read_manifest(archive: zipfile.ZipFile) -> dict:
    try:
        manifest = json.loads(archive.read(MANIFEST))
    except (KeyError, json.JSONDecodeError) as exc:
        raise ApiError(422, "invalid_backup", "Il file non è un backup di ARTESIA.") from exc
    if not isinstance(manifest, dict) or manifest.get("app") != "ARTESIA":
        raise ApiError(422, "invalid_backup", "Il file non è un backup di ARTESIA.")
    if manifest.get("format") != BACKUP_FORMAT:
        raise ApiError(
            422, "unsupported_backup", "Versione del backup non supportata da questa versione."
        )
    files = manifest.get("files")
    if not isinstance(files, list) or not any(f.get("path") == DB_ENTRY for f in files):
        raise ApiError(422, "invalid_backup", "Il backup non contiene il database.")
    return manifest


def inspect_backup(zip_path: Path) -> dict:
    """Informazioni sul contenuto di un backup, senza ripristinarlo."""
    try:
        with zipfile.ZipFile(zip_path) as archive:
            manifest = _read_manifest(archive)
            names = archive.namelist()
    except zipfile.BadZipFile as exc:
        raise ApiError(422, "invalid_backup", "Il file non è un archivio ZIP valido.") from exc
    return {
        "created_at": manifest.get("created_at"),
        "schema": manifest.get("schema"),
        "photos": manifest.get("photos", 0),
        "files": len(manifest["files"]),
        "size_bytes": zip_path.stat().st_size,
        "unexpected_entries": [n for n in names if not _is_safe_name(n)],
    }


def _validate_database(data: bytes, work_dir: Path) -> None:
    if not data.startswith(b"SQLite format 3\x00"):
        raise ApiError(422, "invalid_backup", "Il database nel backup non è un file SQLite valido.")
    probe = work_dir / f"probe-{uuid.uuid4().hex}.sqlite3"
    probe.write_bytes(data)
    try:
        with closing(sqlite3.connect(_read_only_uri(probe), uri=True)) as conn:
            tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if "entities" not in tables or "alembic_version" not in tables:
            raise ApiError(422, "invalid_backup", "Il database nel backup non è un database di ARTESIA.")
    except sqlite3.Error as exc:
        raise ApiError(422, "invalid_backup", f"Il database nel backup è illeggibile: {exc}") from exc
    finally:
        probe.unlink(missing_ok=True)


def restore_backup(settings: Settings, engine: Engine, zip_path: Path) -> dict:
    """Ripristina un backup. Il server non deve avere richieste in corso."""
    if not settings.is_sqlite:
        raise ApiError(501, "backup_unsupported", "Il ripristino è disponibile solo con SQLite.")
    settings.ensure_dirs()
    work_dir = settings.tmp_dir
    token = uuid.uuid4().hex
    new_db = work_dir / f"restore-{token}.sqlite3"
    new_photos = work_dir / f"restore-photos-{token}"
    old_db = work_dir / f"old-{token}.sqlite3"
    old_photos = work_dir / f"old-photos-{token}"

    try:
        with zipfile.ZipFile(zip_path) as archive:
            manifest = _read_manifest(archive)
            if any(not _is_safe_name(name) for name in archive.namelist()):
                raise ApiError(422, "invalid_backup", "Il backup contiene percorsi non validi.")
            for entry in manifest["files"]:
                data = archive.read(entry["path"])
                if len(data) != entry["size"] or _sha256_bytes(data) != entry["sha256"]:
                    raise ApiError(
                        422, "corrupt_backup", f"Il file «{entry['path']}» non corrisponde al manifest."
                    )
            database = archive.read(DB_ENTRY)
            _validate_database(database, work_dir)
            new_db.write_bytes(database)
            new_photos.mkdir(parents=True, exist_ok=True)
            for entry in manifest["files"]:
                if entry["path"].startswith(PHOTOS_PREFIX):
                    target = new_photos / entry["path"][len(PHOTOS_PREFIX) :]
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(entry["path"]) as src, target.open("wb") as dst:
                        shutil.copyfileobj(src, dst)

        safety = create_backup(settings, engine)

        engine.dispose()
        db_path = settings.db_path
        had_db = db_path.exists()
        if had_db:
            os.replace(db_path, old_db)
        for suffix in ("-wal", "-shm"):
            Path(str(db_path) + suffix).unlink(missing_ok=True)
        os.replace(new_db, db_path)

        had_photos = settings.photos_dir.exists()
        if had_photos:
            os.replace(settings.photos_dir, old_photos)
        os.replace(new_photos, settings.photos_dir)
    except ApiError:
        raise
    except (OSError, zipfile.BadZipFile, KeyError) as exc:
        # rimetti lo stato precedente, se lo scambio era già iniziato. Il database va rimesso
        # anche se quello del backup è già al suo posto: resterebbe accanto alle foto vecchie
        if old_db.exists():
            os.replace(old_db, settings.db_path)
        if old_photos.exists() and not settings.photos_dir.exists():
            os.replace(old_photos, settings.photos_dir)
        raise ApiError(500, "restore_failed", f"Ripristino non riuscito: {exc}") from exc
    finally:
        shutil.rmtree(new_photos, ignore_errors=True)
        new_db.unlink(missing_ok=True)

    shutil.rmtree(old_photos, ignore_errors=True)
    old_db.unlink(missing_ok=True)
    return {
        "restored_from": zip_path.name,
        "created_at": manifest.get("created_at"),
        "schema": manifest.get("schema"),
        "files": len(manifest["files"]),
        "photos": manifest.get("photos", 0),
        "safety_backup": safety[0].name,
    }
