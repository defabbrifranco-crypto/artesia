"""Rotte delle fonti documentarie."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from ..schemas import SourceCreate, SourceUpdate
from ..services import sources as service
from .deps import get_session

router = APIRouter(prefix="/api/sources", tags=["sources"])


@router.get("", summary="Elenco delle fonti")
def list_sources(session: Session = Depends(get_session)) -> dict:
    return {"items": service.list_sources(session)}


@router.post("", status_code=201, summary="Registra una fonte")
def create_source(payload: SourceCreate, session: Session = Depends(get_session)) -> dict:
    return service.create_source(session, payload.model_dump())


@router.get("/{source_id}", summary="Dati di una fonte")
def get_source(source_id: int, session: Session = Depends(get_session)) -> dict:
    return service.source_dict(service.get_source(session, source_id))


@router.patch("/{source_id}", summary="Modifica una fonte")
def update_source(
    source_id: int, payload: SourceUpdate, session: Session = Depends(get_session)
) -> dict:
    return service.update_source(session, source_id, payload.model_dump(exclude_unset=True))


@router.delete("/{source_id}", status_code=204, summary="Elimina una fonte")
def delete_source(source_id: int, session: Session = Depends(get_session)) -> Response:
    service.delete_source(session, source_id)
    return Response(status_code=204)
