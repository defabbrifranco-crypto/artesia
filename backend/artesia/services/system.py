"""Dati di sistema: schermata iniziale, statistiche, informazioni sullo stato."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import __version__
from ..config import Settings
from ..errors import ApiError
from ..models import Collection, Entity, Photo, Relation, Source, Visit, VisitItem
from ..search import SearchFilters, search_entities
from ..serialization import iso
from .entities import briefs
from .visits import cover_photo_id, visit_brief

LATEST_WORKS = 8
LATEST_VISITS = 5
BACKUP_NAME_RE = re.compile(r"^artesia-backup-\d{8}-\d{6}(?:-\d+)?\.zip$")


def counts(session: Session) -> dict:
    by_kind = dict(session.execute(select(Entity.kind, func.count()).group_by(Entity.kind)).all())
    return {
        "entities": sum(by_kind.values()),
        "by_kind": by_kind,
        "photos": session.scalar(select(func.count()).select_from(Photo)) or 0,
        "relations": session.scalar(select(func.count()).select_from(Relation)) or 0,
        "sources": session.scalar(select(func.count()).select_from(Source)) or 0,
        "collections": session.scalar(select(func.count()).select_from(Collection)) or 0,
        "visits": session.scalar(select(func.count()).select_from(Visit)) or 0,
    }


def _count(session: Session, model, *conditions) -> int:
    return session.scalar(select(func.count()).select_from(model).where(*conditions)) or 0


def home(session: Session) -> dict:
    """Contenuti della schermata iniziale: ultime opere, ultime visite, conteggi."""
    rows, _total = search_entities(
        session, SearchFilters(kind="artwork", sort="newest"), limit=LATEST_WORKS
    )
    visits = list(
        session.scalars(
            select(Visit).order_by(Visit.visit_date.desc(), Visit.id.desc()).limit(LATEST_VISITS)
        )
    )
    latest_visits = []
    for visit in visits:
        item_count = _count(session, VisitItem, VisitItem.visit_id == visit.id)
        latest_visits.append(
            {
                **visit_brief(visit),
                "item_count": item_count,
                "photo_id": cover_photo_id(session, visit.id),
            }
        )

    return {
        "latest_works": briefs(session, [row["entity"] for row in rows]),
        "latest_visits": latest_visits,
        "counts": counts(session),
    }


def _dir_size(path: Path) -> int:
    if not path.is_dir():
        return 0
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def info(session: Session, settings: Settings, schema: str | None, frontend_built: bool) -> dict:
    """Informazioni tecniche mostrate nella pagina Impostazioni."""
    is_sqlite = settings.is_sqlite
    db_path = settings.db_path
    return {
        "app": "ARTESIA",
        "version": __version__,
        "database": {
            "engine": settings.sqlalchemy_url.get_backend_name(),
            "path": str(db_path) if is_sqlite else None,
            "size_bytes": db_path.stat().st_size if is_sqlite and db_path.exists() else None,
            "schema": schema,
        },
        "photos": {
            "count": _count(session, Photo),
            "size_bytes": _dir_size(settings.photos_dir),
        },
        "server": {
            "host": settings.host,
            "port": settings.port,
            "exposed_on_network": settings.exposed_on_network,
        },
        "frontend_built": frontend_built,
        "max_upload_mb": settings.max_upload_mb,
    }


def list_backups(settings: Settings) -> list[dict]:
    if not settings.backups_dir.is_dir():
        return []
    result = []
    for path in sorted(settings.backups_dir.glob("artesia-backup-*.zip"), reverse=True):
        stat = path.stat()
        result.append(
            {
                "name": path.name,
                "size_bytes": stat.st_size,
                "created_at": iso(
                    datetime.fromtimestamp(stat.st_mtime, tz=UTC).replace(tzinfo=None)
                ),
            }
        )
    return result


def backup_path(settings: Settings, name: str) -> Path:
    """Percorso di un backup presente nella cartella dei backup; rifiuta gli altri nomi."""
    if not BACKUP_NAME_RE.match(name):
        raise ApiError(404, "backup_not_found", "Backup non trovato.")
    path = settings.backups_dir / name
    if not path.is_file():
        raise ApiError(404, "backup_not_found", "Backup non trovato.")
    return path
