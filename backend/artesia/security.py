"""Autenticazione: password, sessioni e controllo dell'origine delle richieste."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import timedelta
from urllib.parse import urlparse

from fastapi import Request
from sqlalchemy import delete
from sqlalchemy.orm import Session

from .errors import ApiError
from .models import AuthConfig, SessionToken, utcnow

COOKIE_NAME = "artesia_session"
MIN_PASSWORD_LENGTH = 8
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**14, 8, 1
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _hash(password: str, salt: str) -> str:
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt.encode("ascii"),
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=32,
    )
    return derived.hex()


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def password_configured(session: Session) -> bool:
    return session.get(AuthConfig, 1) is not None


def set_password(session: Session, password: str) -> None:
    """Imposta o cambia la password e revoca tutte le sessioni esistenti."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ApiError(
            422,
            "weak_password",
            f"La password deve contenere almeno {MIN_PASSWORD_LENGTH} caratteri.",
        )
    salt = secrets.token_hex(16)
    config = session.get(AuthConfig, 1)
    if config is None:
        config = AuthConfig(id=1)
        session.add(config)
    config.password_hash = _hash(password, salt)
    config.salt = salt
    session.execute(delete(SessionToken))
    session.commit()


def verify_password(session: Session, password: str) -> bool:
    config = session.get(AuthConfig, 1)
    if config is None:
        return False
    return hmac.compare_digest(config.password_hash, _hash(password, config.salt))


def create_session(session: Session, days: int) -> tuple[str, object]:
    """Crea una sessione e restituisce (token in chiaro, scadenza). In archivio resta solo l'hash."""
    purge_expired(session)
    token = secrets.token_urlsafe(32)
    expires_at = utcnow() + timedelta(days=days)
    session.add(SessionToken(token_hash=_token_hash(token), expires_at=expires_at))
    session.commit()
    return token, expires_at


def validate_session(session: Session, token: str) -> bool:
    row = session.get(SessionToken, _token_hash(token))
    if row is None:
        return False
    now = utcnow()
    if row.expires_at < now:
        session.delete(row)
        session.commit()
        return False
    # l'ultimo accesso si aggiorna al massimo ogni cinque minuti, per non scrivere a ogni richiesta
    if now - row.last_seen_at > timedelta(minutes=5):
        row.last_seen_at = now
        session.commit()
    return True


def revoke_session(session: Session, token: str) -> None:
    row = session.get(SessionToken, _token_hash(token))
    if row is not None:
        session.delete(row)
        session.commit()


def purge_expired(session: Session) -> None:
    session.execute(delete(SessionToken).where(SessionToken.expires_at < utcnow()))
    session.commit()


def auth_state(request: Request, session: Session) -> dict:
    """Stato dell'autenticazione per la richiesta corrente."""
    configured = password_configured(session)
    if not configured:
        return {"required": False, "authenticated": True}
    token = request.cookies.get(COOKIE_NAME)
    authenticated = bool(token) and validate_session(session, token)
    return {"required": True, "authenticated": authenticated}


def require_auth(request: Request, session: Session) -> dict:
    state = auth_state(request, session)
    if not state["authenticated"]:
        raise ApiError(401, "unauthenticated", "È necessario effettuare l'accesso.")
    return state


def origin_allowed(request: Request) -> bool:
    """Vero se la richiesta non è cross-site.

    Le richieste che modificano dati devono provenire dalla stessa origine. I client
    non browser (per esempio la riga di comando) non inviano `Origin` e sono accettati.
    """
    if request.method in SAFE_METHODS:
        return True
    origin = request.headers.get("origin")
    if not origin:
        return True
    host = request.headers.get("host", "").lower()
    return urlparse(origin).netloc.lower() == host
