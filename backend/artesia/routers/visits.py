"""Rotte del diario museale: visite, opere incontrate, appunti, cronologia."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from ..config import Settings
from ..schemas import ItemCreate, ItemNote, NoteCreate, VisitCreate, VisitUpdate
from ..services import visits as service
from ..services.entities import add_note, list_notes
from .deps import get_session, get_settings

router = APIRouter(prefix="/api", tags=["visits"])


@router.get("/visits", summary="Elenco delle visite")
def list_visits(session: Session = Depends(get_session)) -> dict:
    return {"items": service.list_visits(session)}


@router.post("/visits", status_code=201, summary="Registra una visita")
def create_visit(payload: VisitCreate, session: Session = Depends(get_session)) -> dict:
    visit = service.create_visit(session, **payload.model_dump())
    return service.visit_detail(session, visit.id)


@router.get("/visits/{visit_id}", summary="Visita con opere, foto e appunti")
def get_visit(visit_id: int, session: Session = Depends(get_session)) -> dict:
    return service.visit_detail(session, visit_id)


@router.patch("/visits/{visit_id}", summary="Modifica una visita")
def update_visit(
    visit_id: int, payload: VisitUpdate, session: Session = Depends(get_session)
) -> dict:
    service.update_visit(session, visit_id, payload.model_dump(exclude_unset=True))
    return service.visit_detail(session, visit_id)


@router.delete("/visits/{visit_id}", status_code=204, summary="Elimina una visita")
def delete_visit(
    visit_id: int,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    service.delete_visit(session, settings, visit_id)
    return Response(status_code=204)


@router.post("/visits/{visit_id}/items", status_code=201, summary="Aggiunge un'opera alla visita")
def add_item(visit_id: int, payload: ItemCreate, session: Session = Depends(get_session)) -> dict:
    service.add_item(session, visit_id, payload.entity_id, payload.note)
    return service.visit_detail(session, visit_id)


@router.patch("/visits/{visit_id}/items/{item_id}", summary="Modifica la nota su un'opera")
def update_item(
    visit_id: int, item_id: int, payload: ItemNote, session: Session = Depends(get_session)
) -> dict:
    service.update_item(session, visit_id, item_id, payload.note)
    return service.visit_detail(session, visit_id)


@router.delete("/visits/{visit_id}/items/{item_id}", summary="Toglie un'opera dalla visita")
def remove_item(visit_id: int, item_id: int, session: Session = Depends(get_session)) -> dict:
    service.remove_item(session, visit_id, item_id)
    return service.visit_detail(session, visit_id)


@router.get("/visits/{visit_id}/notes", summary="Appunti della visita")
def visit_notes(visit_id: int, session: Session = Depends(get_session)) -> dict:
    service.get_visit(session, visit_id)
    return {"items": list_notes(session, visit_id=visit_id)}


@router.post("/visits/{visit_id}/notes", status_code=201, summary="Aggiunge un appunto alla visita")
def add_visit_note(
    visit_id: int, payload: NoteCreate, session: Session = Depends(get_session)
) -> dict:
    return add_note(session, payload.body, visit_id=visit_id)


@router.get("/timeline", summary="Cronologia delle opere incontrate")
def timeline(session: Session = Depends(get_session)) -> dict:
    return service.timeline(session)
