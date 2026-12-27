"""Rotte delle collezioni personali."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from ..schemas import CollectionCreate, CollectionUpdate, ItemCreate, ItemNote
from ..services import collections as service
from .deps import get_session

router = APIRouter(prefix="/api/collections", tags=["collections"])


@router.get("", summary="Elenco delle collezioni")
def list_collections(session: Session = Depends(get_session)) -> dict:
    return {"items": service.list_collections(session)}


@router.post("", status_code=201, summary="Crea una collezione")
def create_collection(
    payload: CollectionCreate, session: Session = Depends(get_session)
) -> dict:
    collection = service.create_collection(session, payload.name, payload.description)
    return service.collection_detail(session, collection.id)


@router.get("/{collection_id}", summary="Collezione con le sue opere")
def get_collection(collection_id: int, session: Session = Depends(get_session)) -> dict:
    return service.collection_detail(session, collection_id)


@router.patch("/{collection_id}", summary="Rinomina o descrive una collezione")
def update_collection(
    collection_id: int, payload: CollectionUpdate, session: Session = Depends(get_session)
) -> dict:
    data = payload.model_dump(exclude_unset=True)
    service.update_collection(
        session,
        collection_id,
        name=data.get("name"),
        description=data["description"] if "description" in data else service.KEEP,
    )
    return service.collection_detail(session, collection_id)


@router.delete("/{collection_id}", status_code=204, summary="Elimina una collezione")
def delete_collection(collection_id: int, session: Session = Depends(get_session)) -> Response:
    service.delete_collection(session, collection_id)
    return Response(status_code=204)


@router.post("/{collection_id}/items", status_code=201, summary="Aggiunge un'opera alla collezione")
def add_item(
    collection_id: int, payload: ItemCreate, session: Session = Depends(get_session)
) -> dict:
    service.add_item(session, collection_id, payload.entity_id, payload.note)
    return service.collection_detail(session, collection_id)


@router.patch("/{collection_id}/items/{item_id}", summary="Modifica la nota di un'opera")
def update_item(
    collection_id: int, item_id: int, payload: ItemNote, session: Session = Depends(get_session)
) -> dict:
    service.update_item(session, collection_id, item_id, payload.note)
    return service.collection_detail(session, collection_id)


@router.delete("/{collection_id}/items/{item_id}", summary="Toglie un'opera dalla collezione")
def remove_item(
    collection_id: int, item_id: int, session: Session = Depends(get_session)
) -> dict:
    service.remove_item(session, collection_id, item_id)
    return service.collection_detail(session, collection_id)
