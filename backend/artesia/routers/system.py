"""Rotte di sistema: stato, moduli, registro dei tipi, schermata iniziale."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import __version__
from ..config import Settings
from ..kinds import registry_payload
from ..models import utcnow
from ..modules import base as modules
from ..serialization import iso
from ..services import system as system_service
from ..services.backup import schema_revision
from .deps import get_session, get_settings

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health", summary="Stato del servizio")
def health(session: Session = Depends(get_session)) -> dict:
    session.execute(text("SELECT 1"))
    return {"status": "ok", "app": "ARTESIA", "version": __version__, "time": iso(utcnow())}


@router.get("/modules", summary="Stato dei moduli esterni")
def list_modules() -> dict:
    return {"modules": modules.statuses()}


@router.get("/kinds", summary="Registro dei tipi di entità, dei campi e delle relazioni")
def kinds() -> dict:
    return registry_payload()


@router.get("/home", summary="Contenuti della schermata iniziale")
def home(session: Session = Depends(get_session)) -> dict:
    return system_service.home(session)


@router.get("/system/info", summary="Informazioni tecniche sull'installazione")
def system_info(
    request: Request,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict:
    schema = schema_revision(settings.db_path) if settings.is_sqlite else None
    frontend_built = (request.app.state.frontend_dist / "index.html").is_file()
    return system_service.info(session, settings, schema, frontend_built)


@router.get("/system/request-info", summary="Come è stata raggiunta l'applicazione")
def request_info(request: Request) -> dict:
    """Indirizzo e origine della richiesta corrente: serve a configurare l'accesso da telefono."""
    client = request.client.host if request.client else None
    return {
        "client_ip": client,
        "host": request.headers.get("host"),
        "origin": request.headers.get("origin"),
        "scheme": request.url.scheme,
    }
