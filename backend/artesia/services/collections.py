"""Collezioni personali."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..models import Collection, CollectionItem, Entity, Photo
from ..serialization import iso
from .entities import briefs

KEEP = object()  # segnaposto: «campo non inviato» nelle modifiche parziali


def get_collection(session: Session, collection_id: int) -> Collection:
    collection = session.get(Collection, collection_id)
    if collection is None:
        raise ApiError(404, "collection_not_found", "Collezione non trovata.")
    return collection


def _clean_name(name: str | None) -> str:
    cleaned = (name or "").strip()[:255]
    if not cleaned:
        raise ApiError(422, "missing_name", "Il nome della collezione è obbligatorio.")
    return cleaned


def collection_brief(session: Session, collection: Collection) -> dict:
    count = session.scalar(
        select(func.count()).select_from(CollectionItem).where(CollectionItem.collection_id == collection.id)
    ) or 0
    cover = session.scalar(
        select(Photo.id)
        .join(CollectionItem, CollectionItem.entity_id == Photo.entity_id)
        .where(CollectionItem.collection_id == collection.id)
        .order_by(Photo.is_primary.desc(), Photo.id)
        .limit(1)
    )
    return {
        "id": collection.id,
        "name": collection.name,
        "description": collection.description,
        "item_count": count,
        "cover_photo_id": cover,
        "created_at": iso(collection.created_at),
        "updated_at": iso(collection.updated_at),
    }


def collection_detail(session: Session, collection_id: int) -> dict:
    collection = get_collection(session, collection_id)
    rows = session.execute(
        select(CollectionItem, Entity)
        .join(Entity, Entity.id == CollectionItem.entity_id)
        .where(CollectionItem.collection_id == collection_id)
        .order_by(CollectionItem.position, CollectionItem.id)
    ).all()
    entity_briefs = {b["id"]: b for b in briefs(session, [row[1] for row in rows])}
    payload = collection_brief(session, collection)
    payload["items"] = [
        {
            "id": item.id,
            "entity": entity_briefs[entity.id],
            "note": item.note,
            "position": item.position,
            "added_at": iso(item.added_at),
        }
        for item, entity in rows
    ]
    return payload


def list_collections(session: Session) -> list[dict]:
    return [
        collection_brief(session, c)
        for c in session.scalars(select(Collection).order_by(Collection.name))
    ]


def create_collection(session: Session, name: str, description: str | None = None) -> Collection:
    cleaned = _clean_name(name)
    if session.scalar(select(Collection.id).where(func.lower(Collection.name) == cleaned.lower())):
        raise ApiError(409, "duplicate_collection", "Esiste già una collezione con questo nome.")
    collection = Collection(name=cleaned, description=(description or "").strip() or None)
    session.add(collection)
    session.commit()
    return collection


def update_collection(
    session: Session,
    collection_id: int,
    *,
    name: str | None = None,
    description: Any = KEEP,
) -> Collection:
    collection = get_collection(session, collection_id)
    if name is not None:
        cleaned = _clean_name(name)
        clash = session.scalar(
            select(Collection.id).where(
                func.lower(Collection.name) == cleaned.lower(), Collection.id != collection_id
            )
        )
        if clash:
            raise ApiError(409, "duplicate_collection", "Esiste già una collezione con questo nome.")
        collection.name = cleaned
    if description is not KEEP:
        collection.description = (description or "").strip() or None
    session.commit()
    return collection


def delete_collection(session: Session, collection_id: int) -> None:
    session.delete(get_collection(session, collection_id))
    session.commit()


def add_item(
    session: Session, collection_id: int, entity_id: Any, note: str | None = None
) -> CollectionItem:
    collection = get_collection(session, collection_id)
    entity = session.get(Entity, int(entity_id))
    if entity is None:
        raise ApiError(422, "invalid_reference", "L'entità indicata non esiste.")
    if session.scalar(
        select(CollectionItem.id).where(
            CollectionItem.collection_id == collection.id, CollectionItem.entity_id == entity.id
        )
    ):
        raise ApiError(409, "duplicate_item", "L'opera è già presente nella collezione.")
    position = (
        session.scalar(
            select(CollectionItem.position)
            .where(CollectionItem.collection_id == collection.id)
            .order_by(CollectionItem.position.desc())
            .limit(1)
        )
        or 0
    ) + 1
    item = CollectionItem(
        collection_id=collection.id,
        entity_id=entity.id,
        note=(note or "").strip() or None,
        position=position,
    )
    session.add(item)
    session.commit()
    return item


def update_item(session: Session, collection_id: int, item_id: int, note: str | None) -> CollectionItem:
    item = session.get(CollectionItem, item_id)
    if item is None or item.collection_id != collection_id:
        raise ApiError(404, "item_not_found", "Elemento della collezione non trovato.")
    item.note = (note or "").strip() or None
    session.commit()
    return item


def remove_item(session: Session, collection_id: int, item_id: int) -> None:
    item = session.get(CollectionItem, item_id)
    if item is None or item.collection_id != collection_id:
        raise ApiError(404, "item_not_found", "Elemento della collezione non trovato.")
    session.delete(item)
    session.commit()
