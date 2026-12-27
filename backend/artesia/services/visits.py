"""Diario museale: visite, opere incontrate e cronologia."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import Settings
from ..errors import ApiError
from ..models import Entity, Photo, UserEntry, Visit, VisitItem
from ..serialization import iso, parse_date
from ..storage import delete_photo_files
from .entities import briefs, list_notes, list_photos, mark_seen


def get_visit(session: Session, visit_id: int) -> Visit:
    visit = session.get(Visit, visit_id)
    if visit is None:
        raise ApiError(404, "visit_not_found", "Visita non trovata.")
    return visit


def visit_brief(visit: Visit) -> dict:
    return {
        "id": visit.id,
        "uid": visit.uid,
        "museum_id": visit.museum_id,
        "museum_name": visit.museum_name,
        "place_id": visit.place_id,
        "city": visit.city,
        "visit_date": iso(visit.visit_date),
        "notes": visit.notes,
    }


def cover_photo_id(session: Session, visit_id: int) -> int | None:
    """Foto di copertina di una visita: una sua foto, oppure quella della prima opera incontrata."""
    cover = session.scalar(
        select(Photo.id)
        .where(Photo.visit_id == visit_id)
        .order_by(Photo.is_primary.desc(), Photo.id)
        .limit(1)
    )
    if cover is None:
        cover = session.scalar(
            select(Photo.id)
            .join(VisitItem, VisitItem.entity_id == Photo.entity_id)
            .where(VisitItem.visit_id == visit_id)
            .order_by(VisitItem.position, VisitItem.id, Photo.is_primary.desc(), Photo.id)
            .limit(1)
        )
    return cover


def list_visits(session: Session) -> list[dict]:
    """Elenco delle visite, dalla più recente, con il numero di opere e la foto di copertina."""
    result = []
    for visit in session.scalars(
        select(Visit).order_by(Visit.visit_date.desc(), Visit.id.desc())
    ):
        item_count = session.scalar(
            select(func.count()).select_from(VisitItem).where(VisitItem.visit_id == visit.id)
        ) or 0
        result.append(
            {**visit_brief(visit), "item_count": item_count, "photo_id": cover_photo_id(session, visit.id)}
        )
    return result


def visit_detail(session: Session, visit_id: int) -> dict:
    visit = get_visit(session, visit_id)
    rows = session.execute(
        select(VisitItem, Entity)
        .join(Entity, Entity.id == VisitItem.entity_id)
        .where(VisitItem.visit_id == visit_id)
        .order_by(VisitItem.position, VisitItem.id)
    ).all()
    entity_briefs = {b["id"]: b for b in briefs(session, [row[1] for row in rows])}
    museum = session.get(Entity, visit.museum_id) if visit.museum_id else None
    payload = visit_brief(visit)
    payload.update(
        {
            "museum": briefs(session, [museum])[0] if museum else None,
            "created_at": iso(visit.created_at),
            "updated_at": iso(visit.updated_at),
            "items": [
                {
                    "id": item.id,
                    "entity": entity_briefs[entity.id],
                    "note": item.note,
                    "position": item.position,
                }
                for item, entity in rows
            ],
            "photos": list_photos(session, visit_id=visit_id),
            "entries": list_notes(session, visit_id=visit_id),
        }
    )
    return payload


def _resolve_museum(session: Session, museum_id: Any) -> Entity | None:
    if museum_id is None:
        return None
    museum = session.get(Entity, int(museum_id))
    if museum is None or museum.kind != "museum":
        raise ApiError(422, "invalid_reference", "Il museo indicato non esiste.")
    return museum


def _resolve_place(session: Session, place_id: Any) -> Entity | None:
    if place_id is None:
        return None
    place = session.get(Entity, int(place_id))
    if place is None or place.kind != "place":
        raise ApiError(422, "invalid_reference", "Il luogo indicato non esiste.")
    return place


def create_visit(
    session: Session,
    *,
    museum_id: Any = None,
    museum_name: str | None = None,
    place_id: Any = None,
    city: str | None = None,
    visit_date: Any,
    notes: str | None = None,
    items: list[dict] | None = None,
) -> Visit:
    visit_date = parse_date(visit_date)
    if visit_date is None:
        raise ApiError(422, "invalid_date", "La data della visita è obbligatoria.")
    museum = _resolve_museum(session, museum_id)
    _resolve_place(session, place_id)
    name = (museum.name if museum else (museum_name or "")).strip()
    if not name:
        raise ApiError(422, "missing_museum_name", "Indica il museo della visita.")
    if city is not None:
        city = city.strip() or None
    visit = Visit(
        museum_id=museum.id if museum else None,
        museum_name=name[:255],
        place_id=int(place_id) if place_id is not None else None,
        city=city[:120] if city else None,
        visit_date=visit_date,
        notes=(notes or "").strip() or None,
    )
    session.add(visit)
    session.flush()
    for item in items or []:
        _add_item(session, visit, item["entity_id"], item.get("note"), commit=False)
    session.commit()
    return visit


def update_visit(session: Session, visit_id: int, data: dict[str, Any]) -> Visit:
    visit = get_visit(session, visit_id)
    if "museum_id" in data:
        museum = _resolve_museum(session, data["museum_id"])
        visit.museum_id = museum.id if museum else None
        if museum:
            visit.museum_name = museum.name
    if "museum_name" in data:
        name = (data["museum_name"] or "").strip()
        if visit.museum_id is None:
            if not name:
                raise ApiError(422, "missing_museum_name", "Indica il museo della visita.")
            visit.museum_name = name[:255]
    if "place_id" in data:
        place = _resolve_place(session, data["place_id"])
        visit.place_id = place.id if place else None
    if "city" in data:
        visit.city = (data["city"] or "").strip()[:120] or None
    if "visit_date" in data:
        parsed = parse_date(data["visit_date"])
        if parsed is None:
            raise ApiError(422, "invalid_date", "La data della visita non è valida.")
        visit.visit_date = parsed
    if "notes" in data:
        visit.notes = (data["notes"] or "").strip() or None
    session.commit()
    return visit


def _add_item(
    session: Session, visit: Visit, entity_id: Any, note: str | None, *, commit: bool
) -> VisitItem:
    entity = session.get(Entity, int(entity_id))
    if entity is None:
        raise ApiError(422, "invalid_reference", "L'opera indicata non esiste.")
    if session.scalar(
        select(VisitItem.id).where(
            VisitItem.visit_id == visit.id, VisitItem.entity_id == entity.id
        )
    ):
        raise ApiError(409, "duplicate_item", "L'opera è già presente in questa visita.")
    position = (
        session.scalar(
            select(VisitItem.position)
            .where(VisitItem.visit_id == visit.id)
            .order_by(VisitItem.position.desc())
            .limit(1)
        )
        or 0
    ) + 1
    item = VisitItem(
        visit_id=visit.id,
        entity_id=entity.id,
        note=(note or "").strip() or None,
        position=position,
    )
    session.add(item)
    mark_seen(session, entity.id, visit.visit_date)
    if commit:
        session.commit()
    return item


def add_item(session: Session, visit_id: int, entity_id: Any, note: str | None = None) -> VisitItem:
    visit = get_visit(session, visit_id)
    try:
        return _add_item(session, visit, entity_id, note, commit=True)
    except IntegrityError:
        session.rollback()
        raise ApiError(409, "duplicate_item", "L'opera è già presente in questa visita.") from None


def update_item(session: Session, visit_id: int, item_id: int, note: str | None) -> VisitItem:
    item = session.get(VisitItem, item_id)
    if item is None or item.visit_id != visit_id:
        raise ApiError(404, "item_not_found", "Opera della visita non trovata.")
    item.note = (note or "").strip() or None
    session.commit()
    return item


def remove_item(session: Session, visit_id: int, item_id: int) -> None:
    item = session.get(VisitItem, item_id)
    if item is None or item.visit_id != visit_id:
        raise ApiError(404, "item_not_found", "Opera della visita non trovata.")
    session.delete(item)
    session.commit()


def delete_visit(session: Session, settings: Settings, visit_id: int) -> None:
    visit = get_visit(session, visit_id)
    photo_ids = list(session.scalars(select(Photo.id).where(Photo.visit_id == visit_id)))
    session.delete(visit)
    session.commit()
    for photo_id in photo_ids:
        delete_photo_files(settings, photo_id)


def timeline(session: Session) -> dict:
    """Cronologia delle opere incontrate: visite in ordine di data e opere viste fuori da una visita."""
    visits = list(
        session.scalars(select(Visit).order_by(Visit.visit_date.desc(), Visit.id.desc()))
    )
    visit_entries = []
    seen_in_visits: set[int] = set()
    for visit in visits:
        rows = session.execute(
            select(VisitItem, Entity)
            .join(Entity, Entity.id == VisitItem.entity_id)
            .where(VisitItem.visit_id == visit.id)
            .order_by(VisitItem.position, VisitItem.id)
        ).all()
        entity_briefs = {b["id"]: b for b in briefs(session, [row[1] for row in rows])}
        items = []
        for item, entity in rows:
            seen_in_visits.add(entity.id)
            items.append({"entity": entity_briefs[entity.id], "note": item.note})
        visit_entries.append({**visit_brief(visit), "items": items})

    seen_rows = session.execute(
        select(UserEntry, Entity)
        .join(Entity, Entity.id == UserEntry.entity_id)
        .where(UserEntry.seen_at.is_not(None))
        .order_by(UserEntry.seen_at.desc(), Entity.name_sort)
    ).all()
    seen_only = [row for row in seen_rows if row[1].id not in seen_in_visits]
    seen_briefs = {b["id"]: b for b in briefs(session, [row[1] for row in seen_only])}

    return {
        "visits": visit_entries,
        "seen": [
            {"entity": seen_briefs[entity.id], "seen_at": iso(entry.seen_at)}
            for entry, entity in seen_only
        ],
    }
