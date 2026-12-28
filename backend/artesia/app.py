"""Applicazione FastAPI: fabbrica, controlli sulle richieste, risorse statiche."""

from __future__ import annotations

import logging
import mimetypes
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from starlette.datastructures import MutableHeaders

from . import __version__
from .config import ROOT, Settings, load_settings
from .db import make_engine, make_session_factory
from .errors import ApiError, register_error_handlers
from .logging_setup import setup_logging
from .migrate import upgrade_database
from .routers import auth, collections, data, entities, photos, sources, system, visits
from .security import origin_allowed, require_auth

logger = logging.getLogger("artesia.http")

# rotte accessibili senza autenticazione
PUBLIC_PATHS = {"/api/health", "/api/auth/state", "/api/auth/login", "/api/auth/logout"}

# rotte che accettano corpi più grandi del limite previsto per le immagini
LARGE_BODY_LIMITS = {
    "/api/system/restore": data.MAX_BACKUP_BYTES,
    "/api/system/import": data.MAX_BACKUP_BYTES,
}
BODY_SLACK = 1024 * 1024  # margine per l'overhead dei moduli multipart

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; connect-src 'self'; font-src 'self'; object-src 'none'; "
        "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
    ),
}

MEDIA_TYPES = {
    ".css": "text/css",
    ".html": "text/html; charset=utf-8",
    ".ico": "image/x-icon",
    ".js": "text/javascript",
    ".json": "application/json",
    ".mjs": "text/javascript",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".txt": "text/plain; charset=utf-8",
    ".webmanifest": "application/manifest+json",
    ".webp": "image/webp",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
}


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


class Guard:
    """Controlli su ogni richiesta HTTP: origine, accesso, manutenzione, dimensione.

    È un middleware ASGI puro: non legge il corpo della richiesta e non lo consuma.
    """

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        path = scope["path"]
        is_api = path == "/api" or path.startswith("/api/")
        if is_api:
            rejection = self._check(request, path)
            if rejection is not None:
                await rejection(scope, receive, send)
                return

        started = time.perf_counter()
        status = 0

        async def send_wrapper(message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    headers[name] = value
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            duration_ms = (time.perf_counter() - started) * 1000
            if is_api and not path.endswith("/image"):
                logger.info(
                    "%s %s → %s (%.0f ms)", request.method, path, status or "?", duration_ms
                )
            else:
                logger.debug(
                    "%s %s → %s (%.0f ms)", request.method, path, status or "?", duration_ms
                )

    def _check(self, request: Request, path: str) -> JSONResponse | None:
        state = request.app.state
        settings: Settings = state.settings

        if state.restoring:
            return _error(
                503,
                "maintenance",
                "Ripristino in corso. Attendi qualche secondo e ricarica la pagina.",
            )

        if not origin_allowed(request):
            return _error(403, "cross_origin", "La richiesta proviene da un'altra origine.")

        length = request.headers.get("content-length")
        if length and length.isdigit():
            limit = LARGE_BODY_LIMITS.get(
                path, settings.max_upload_mb * 1024 * 1024 + BODY_SLACK
            )
            if int(length) > limit:
                return _error(413, "payload_too_large", "Il contenuto inviato è troppo grande.")

        if path not in PUBLIC_PATHS:
            session = state.session_factory()
            try:
                require_auth(request, session)
            except ApiError as exc:
                return JSONResponse(status_code=exc.status, content=exc.payload())
            finally:
                session.close()
        return None


def _mount_frontend(app: FastAPI, dist: Path) -> None:
    """Serve l'interfaccia compilata (frontend/dist). Le risorse assenti tornano index.html."""

    @app.get("/{full_path:path}", include_in_schema=False)
    def frontend(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise ApiError(404, "not_found", "Risorsa non trovata.")
        index = dist / "index.html"
        if not index.is_file():
            return HTMLResponse(
                "<!doctype html><html lang=\"it\"><meta charset=\"utf-8\">"
                "<title>ARTESIA</title>"
                "<body style=\"font-family: Georgia, serif; max-width: 40rem; margin: 4rem auto;\">"
                "<h1>ARTESIA</h1>"
                "<p>L'interfaccia non è ancora compilata. Esegui <code>npm run build</code> "
                "nella cartella <code>frontend</code> e ricarica la pagina.</p>"
                "<p>Le API rispondono su <code>/api/health</code>.</p></body></html>",
                status_code=503,
            )
        if full_path:
            candidate = (dist / full_path).resolve()
            if candidate.is_file() and dist.resolve() in candidate.parents:
                media_type = MEDIA_TYPES.get(candidate.suffix.lower()) or mimetypes.guess_type(
                    candidate.name
                )[0]
                cache = (
                    "public, max-age=31536000, immutable"
                    if full_path.startswith("assets/")
                    else "no-cache"
                )
                return FileResponse(
                    candidate, media_type=media_type, headers={"Cache-Control": cache}
                )
        return FileResponse(index, media_type="text/html", headers={"Cache-Control": "no-cache"})


def create_app(settings: Settings | None = None) -> FastAPI:
    """Costruisce l'applicazione. All'avvio aggiorna lo schema del database."""
    settings = settings or load_settings()
    settings.ensure_dirs()
    setup_logging(settings)
    upgrade_database(settings)

    engine = make_engine(settings.sqlalchemy_url)
    app = FastAPI(
        title="ARTESIA",
        version=__version__,
        description=(
            "Enciclopedia personale dell'arte, riconoscimento delle opere e diario museale. "
            "API REST in sola lettura per le fonti esterne; tutti i dati sono locali."
        ),
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    app.state.restoring = False

    register_error_handlers(app)
    app.add_middleware(Guard)
    for router in (
        system.router,
        auth.router,
        entities.router,
        photos.router,
        collections.router,
        visits.router,
        sources.router,
        data.router,
    ):
        app.include_router(router)
    dist = settings.frontend_dist or ROOT / "frontend" / "dist"
    app.state.frontend_dist = dist
    _mount_frontend(app, dist)
    logger.info(
        "ARTESIA %s pronta: database %s, ascolto su %s:%s",
        __version__,
        settings.sqlalchemy_url.get_backend_name(),
        settings.host,
        settings.port,
    )
    return app
