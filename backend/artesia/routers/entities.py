"""Rotte delle entità: elenco e ricerca, schede, relazioni, dati personali, fonti."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from ..config import Settings
from ..schemas import (
    AssertionCreate,
    EntityCreate,
    EntityUpdate,
    NoteCreate,
    PersonalUpdate,
    RelationCreate,
    TagsUpdate,
)
from ..search import SearchFilters, search_entities
from ..services import entities as service
from .deps import get_session, get_settings

router = APIRouter(prefix="/api", tags=["entities"])


def _list(
    session: Session,
    q: str | None,
    kind: str | None,
    artist_id: int | None,
    museum_id: int | None,
    movement_id: int | None,
    period_id: int | None,
    object_type: str | None,
    technique: str | None,
    place_id: int | None,
    subject_id: int | None,
    related_id: int | None,
    date_from: int | None,
    date_to: int | None,
    tag: str | None,
    favorite: bool | None,
    seen: bool | None,
    collection_id: int | None,
    sort: str,
    limit: int,
    offset: int,
) -> dict:
    filters = SearchFilters(
        q=q.strip() if q and q.strip() else None,
        kind=kind or None,
        artist_id=artist_id,
        museum_id=museum_id,
        movement_id=movement_id,
        period_id=period_id,
        object_type=object_type or None,
        technique=technique or None,
        place_id=place_id,
        subject_id=subject_id,
        related_id=related_id,
        date_from=date_from,
        date_to=date_to,
        tag=tag or None,
        favorite=favorite,
        seen=seen,
        collection_id=collection_id,
        sort=sort,
    )
    rows, total = search_entities(session, filters, limit=limit, offset=offset)
    by_id = {b["id"]: b for b in service.briefs(session, [row["entity"] for row in rows])}
    items = []
    for row in rows:
        item = by_id[row["entity"].id]
        item["score"] = row["score"]
        item["snippet"] = row["snippet"]
        items.append(item)
    return {"items": items, "total": total, "limit": limit, "offset": offset}


def _search_params(
    q: str | None = Query(None, description="Testo cercato (titolo, autore, descrizione…)"),
    kind: str | None = Query(None, description="Tipo di entità: artwork, artist, museum…"),
    artist_id: int | None = None,
    museum_id: int | None = None,
    movement_id: int | None = None,
    period_id: int | None = None,
    object_type: str | None = None,
    technique: str | None = None,
    place_id: int | None = None,
    subject_id: int | None = None,
    related_id: int | None = Query(None, description="Entità collegata da una relazione"),
    date_from: int | None = Query(None, description="Anno iniziale"),
    date_to: int | None = Query(None, description="Anno finale"),
    tag: str | None = None,
    favorite: bool | None = None,
    seen: bool | None = Query(None, description="Vero: solo opere già viste; falso: mai viste"),
    collection_id: int | None = None,
    sort: str = Query("relevance", description="relevance, name, newest, oldest, date"),
    limit: int = Query(24, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> dict:
    return {
        "q": q,
        "kind": kind,
        "artist_id": artist_id,
        "museum_id": museum_id,
        "movement_id": movement_id,
        "period_id": period_id,
        "object_type": object_type,
        "technique": technique,
        "place_id": place_id,
        "subject_id": subject_id,
        "related_id": related_id,
        "date_from": date_from,
        "date_to": date_to,
        "tag": tag,
        "favorite": favorite,
        "seen": seen,
        "collection_id": collection_id,
        "sort": sort,
        "limit": limit,
        "offset": offset,
    }


@router.get("/entities", summary="Elenco e ricerca delle entità con filtri combinabili")
def list_entities(
    params: dict = Depends(_search_params), session: Session = Depends(get_session)
) -> dict:
    return _list(session, **params)


@router.get("/search", summary="Ricerca delle entità (come /api/entities)")
def search(
    params: dict = Depends(_search_params), session: Session = Depends(get_session)
) -> dict:
    return _list(session, **params)


@router.post("/entities", status_code=201, summary="Crea un'entità")
def create_entity(
    payload: EntityCreate, session: Session = Depends(get_session)
) -> dict:
    entity = service.create_entity(session, payload.kind, payload.data, payload.tags)
    return service.entity_detail(session, entity.id)


@router.get("/entities/{entity_id}", summary="Scheda completa di un'entità")
def get_entity(entity_id: int, session: Session = Depends(get_session)) -> dict:
    return service.entity_detail(session, entity_id)


@router.patch("/entities/{entity_id}", summary="Modifica i campi di un'entità")
def update_entity(
    entity_id: int, payload: EntityUpdate, session: Session = Depends(get_session)
) -> dict:
    service.update_entity(session, entity_id, payload.data, payload.tags)
    return service.entity_detail(session, entity_id)


@router.delete("/entities/{entity_id}", status_code=204, summary="Elimina un'entità")
def delete_entity(
    entity_id: int,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    service.delete_entity(session, settings, entity_id)
    return Response(status_code=204)


# --- relazioni ---


@router.get("/entities/{entity_id}/related", summary="Relazioni di un'entità")
def related(entity_id: int, session: Session = Depends(get_session)) -> dict:
    service.get_entity(session, entity_id)
    return {"relations": service.list_relations(session, entity_id)}


@router.post("/entities/{entity_id}/relations", status_code=201, summary="Aggiunge una relazione")
def add_relation(
    entity_id: int, payload: RelationCreate, session: Session = Depends(get_session)
) -> dict:
    service.add_relation(
        session, entity_id, payload.target_id, payload.type, payload.note, payload.citation_id
    )
    return {"relations": service.list_relations(session, entity_id)}


@router.delete("/relations/{relation_id}", status_code=204, summary="Elimina una relazione")
def delete_relation(relation_id: int, session: Session = Depends(get_session)) -> Response:
    service.delete_relation(session, relation_id)
    return Response(status_code=204)


# --- dati personali ---


@router.get("/entities/{entity_id}/personal", summary="Voto, preferito e data in cui è stata vista")
def get_personal(entity_id: int, session: Session = Depends(get_session)) -> dict:
    service.get_entity(session, entity_id)
    return service.get_personal(session, entity_id)


@router.put("/entities/{entity_id}/personal", summary="Aggiorna i dati personali")
def set_personal(
    entity_id: int, payload: PersonalUpdate, session: Session = Depends(get_session)
) -> dict:
    return service.set_personal(
        session,
        entity_id,
        rating=payload.rating,
        favorite=payload.favorite,
        seen_at=payload.seen_at,
    )


@router.put("/entities/{entity_id}/tags", summary="Sostituisce i tag di un'entità")
def set_tags(entity_id: int, payload: TagsUpdate, session: Session = Depends(get_session)) -> dict:
    entity = service.get_entity(session, entity_id)
    return {"tags": service.set_tags(session, entity, payload.tags)}


@router.get("/entities/{entity_id}/notes", summary="Appunti personali su un'entità")
def list_notes(entity_id: int, session: Session = Depends(get_session)) -> dict:
    service.get_entity(session, entity_id)
    return {"items": service.list_notes(session, entity_id=entity_id)}


@router.post("/entities/{entity_id}/notes", status_code=201, summary="Aggiunge un appunto")
def add_note(entity_id: int, payload: NoteCreate, session: Session = Depends(get_session)) -> dict:
    return service.add_note(session, payload.body, entity_id=entity_id)


@router.patch("/notes/{note_id}", summary="Modifica un appunto")
def update_note(note_id: int, payload: NoteCreate, session: Session = Depends(get_session)) -> dict:
    return service.update_note(session, note_id, payload.body)


@router.delete("/notes/{note_id}", status_code=204, summary="Elimina un appunto")
def delete_note(note_id: int, session: Session = Depends(get_session)) -> Response:
    service.delete_note(session, note_id)
    return Response(status_code=204)


# --- informazioni con statuto e fonte ---


@router.get(
    "/entities/{entity_id}/assertions",
    summary="Informazioni documentate, ipotesi e interpretazioni",
)
def list_assertions(entity_id: int, session: Session = Depends(get_session)) -> dict:
    service.get_entity(session, entity_id)
    return {"items": service.list_assertions(session, entity_id)}


@router.post(
    "/entities/{entity_id}/assertions",
    status_code=201,
    summary="Aggiunge un'informazione con fonte e statuto",
)
def add_assertion(
    entity_id: int, payload: AssertionCreate, session: Session = Depends(get_session)
) -> dict:
    return service.add_assertion(
        session,
        entity_id,
        field=payload.field,
        value=payload.value,
        source_id=payload.source_id,
        status=payload.status,
        reliability=payload.reliability,
        note=payload.note,
    )


@router.delete("/assertions/{assertion_id}", status_code=204, summary="Elimina un'informazione")
def delete_assertion(assertion_id: int, session: Session = Depends(get_session)) -> Response:
    service.delete_assertion(session, assertion_id)
    return Response(status_code=204)
