"""Rotte di autenticazione."""

from __future__ import annotations

import threading
import time

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from ..config import Settings
from ..errors import ApiError
from ..schemas import LoginRequest, PasswordChange
from ..security import (
    COOKIE_NAME,
    auth_state,
    create_session,
    password_configured,
    require_auth,
    revoke_session,
    set_password,
    verify_password,
)
from .deps import get_session, get_settings

router = APIRouter(prefix="/api/auth", tags=["auth"])

MAX_ATTEMPTS = 5
ATTEMPT_WINDOW = 300  # secondi


class LoginLimiter:
    """Limita i tentativi falliti per indirizzo del client, per rallentare la forza bruta."""

    def __init__(self) -> None:
        self._failures: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def blocked(self, client: str) -> bool:
        with self._lock:
            attempts = [t for t in self._failures.get(client, []) if time.monotonic() - t < ATTEMPT_WINDOW]
            self._failures[client] = attempts
            return len(attempts) >= MAX_ATTEMPTS

    def failed(self, client: str) -> None:
        with self._lock:
            self._failures.setdefault(client, []).append(time.monotonic())

    def succeeded(self, client: str) -> None:
        with self._lock:
            self._failures.pop(client, None)


_limiter = LoginLimiter()


def _client(request: Request) -> str:
    return request.client.host if request.client else "sconosciuto"


def _set_cookie(response: Response, token: str, days: int) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=days * 86400,
        httponly=True,
        samesite="lax",
        path="/",
        secure=False,  # l'accesso in rete locale avviene su HTTP
    )


@router.get("/state", summary="Stato dell'accesso")
def state(request: Request, session: Session = Depends(get_session)) -> dict:
    return auth_state(request, session)


@router.post("/login", summary="Accesso con password")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict:
    if not password_configured(session):
        return {"required": False, "authenticated": True}
    client = _client(request)
    if _limiter.blocked(client):
        raise ApiError(
            429,
            "too_many_attempts",
            "Troppi tentativi falliti. Attendi qualche minuto prima di riprovare.",
        )
    if not verify_password(session, payload.password):
        _limiter.failed(client)
        raise ApiError(401, "invalid_password", "Password non corretta.")
    _limiter.succeeded(client)
    token, _expires = create_session(session, settings.session_days)
    _set_cookie(response, token, settings.session_days)
    return {"required": True, "authenticated": True}


@router.post("/logout", summary="Chiusura della sessione")
def logout(
    request: Request, response: Response, session: Session = Depends(get_session)
) -> dict:
    token = request.cookies.get(COOKIE_NAME)
    if token:
        revoke_session(session, token)
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"required": password_configured(session), "authenticated": False}


@router.post("/password", summary="Imposta o cambia la password")
def change_password(
    payload: PasswordChange,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict:
    state_info = require_auth(request, session)
    if state_info["required"]:
        if not payload.current_password or not verify_password(session, payload.current_password):
            raise ApiError(401, "invalid_password", "La password attuale non è corretta.")
    set_password(session, payload.new_password)
    # le altre sessioni sono state revocate: ne viene aperta una nuova per questo client
    token, _expires = create_session(session, settings.session_days)
    _set_cookie(response, token, settings.session_days)
    return {"required": True, "authenticated": True}
