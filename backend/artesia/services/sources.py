"""Fonti documentarie."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..kinds import RELIABILITY_LEVELS, SOURCE_TYPES
from ..models import Source
from ..serialization import parse_date
from .entities import source_dict

FIELDS = (
    "title",
    "author",
    "publisher",
    "year",
    "url",
    "accessed_at",
    "source_type",
    "catalog_id",
    "reliability",
    "license",
    "notes",
)


def list_sources(session: Session) -> list[dict]:
    return [source_dict(s) for s in session.scalars(select(Source).order_by(Source.title))]


def get_source(session: Session, source_id: int) -> Source:
    source = session.get(Source, source_id)
    if source is None:
        raise ApiError(404, "source_not_found", "Fonte non trovata.")
    return source


def apply_source_fields(source: Source, data: dict[str, Any]) -> None:
    unknown = sorted(set(data) - set(FIELDS))
    if unknown:
        raise ApiError(422, "unknown_field", "Campi sconosciuti: " + ", ".join(unknown))
    if not source.title and not (data.get("title") or "").strip():
        raise ApiError(422, "missing_title", "Il titolo della fonte è obbligatorio.")
    if "title" in data:
        title = (data["title"] or "").strip()
        if not title:
            raise ApiError(422, "missing_title", "Il titolo della fonte è obbligatorio.")
        source.title = title[:500]
    for name in ("author", "publisher", "url", "catalog_id", "license", "notes"):
        if name in data:
            value = (data[name] or "").strip() if isinstance(data[name], str) else data[name]
            setattr(source, name, value or None)
    if "year" in data and data["year"] is not None:
        try:
            source.year = int(data["year"])
        except (TypeError, ValueError):
            raise ApiError(422, "invalid_field", "L'anno della fonte non è valido.") from None
    elif "year" in data:
        source.year = None
    if "accessed_at" in data:
        source.accessed_at = parse_date(data["accessed_at"])
    if "source_type" in data:
        value = data["source_type"] or None
        if value is not None and value not in SOURCE_TYPES:
            raise ApiError(422, "invalid_field", f"Tipo di fonte non valido: {value}")
        source.source_type = value
    if "reliability" in data:
        value = data["reliability"] or None
        if value is not None and value not in RELIABILITY_LEVELS:
            raise ApiError(422, "invalid_field", f"Affidabilità non valida: {value}")
        source.reliability = value


def create_source(session: Session, data: dict[str, Any]) -> dict:
    source = Source(title="")
    apply_source_fields(source, data)
    session.add(source)
    session.commit()
    return source_dict(source)


def update_source(session: Session, source_id: int, data: dict[str, Any]) -> dict:
    source = get_source(session, source_id)
    apply_source_fields(source, data)
    session.commit()
    return source_dict(source)


def delete_source(session: Session, source_id: int) -> None:
    session.delete(get_source(session, source_id))
    session.commit()
