"""Riga di comando di ARTESIA: `python -m artesia <comando>`."""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from pathlib import Path

from . import __version__
from .config import ROOT, load_settings
from .db import make_engine, make_session_factory
from .errors import ApiError
from .migrate import make_config, upgrade_database


def _settings(args) -> object:
    settings = load_settings()
    overrides = {}
    if getattr(args, "data_dir", None):
        overrides["data_dir"] = Path(args.data_dir).expanduser().resolve()
    return settings.with_overrides(**overrides) if overrides else settings


def _open(settings):
    engine = make_engine(settings.sqlalchemy_url)
    return engine, make_session_factory(engine)()


def _print(data) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def cmd_serve(args) -> int:
    import uvicorn

    from .app import create_app
    from .security import password_configured

    settings = _settings(args)
    overrides = {}
    if args.host:
        overrides["host"] = args.host
    if args.port:
        overrides["port"] = args.port
    settings = settings.with_overrides(**overrides)
    app = create_app(settings)
    if settings.exposed_on_network:
        with app.state.session_factory() as session:
            if not password_configured(session):
                print(
                    "ARTESIA è in ascolto su un indirizzo di rete ma non ha una password.\n"
                    "Impostala prima: python -m artesia password\n"
                    "Oppure avvia il server solo in locale: python -m artesia serve",
                    file=sys.stderr,
                )
                return 2
    print(f"ARTESIA {__version__} — http://{settings.host}:{settings.port}")
    uvicorn.run(
        app,
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
        access_log=False,
    )
    return 0


def cmd_migrate(args) -> int:
    settings = _settings(args)
    settings.ensure_dirs()
    upgrade_database(settings)
    print("Schema aggiornato.")
    return 0


def cmd_password(args) -> int:
    from .security import MIN_PASSWORD_LENGTH, set_password

    settings = _settings(args)
    settings.ensure_dirs()
    upgrade_database(settings)
    engine, session = _open(settings)
    try:
        password = args.password
        if not password:
            password = getpass.getpass("Nuova password: ")
            if password != getpass.getpass("Ripeti la password: "):
                print("Le due password non coincidono.", file=sys.stderr)
                return 1
        set_password(session, password)
        print(
            f"Password impostata (almeno {MIN_PASSWORD_LENGTH} caratteri). "
            "Le sessioni esistenti sono state revocate."
        )
    finally:
        session.close()
        engine.dispose()
    return 0


def cmd_backup(args) -> int:
    from .services.backup import create_backup

    settings = _settings(args)
    settings.ensure_dirs()
    upgrade_database(settings)
    engine, _session = _open(settings)
    try:
        path, manifest = create_backup(settings, engine)
    finally:
        engine.dispose()
    print(path)
    print(f"{manifest['photos']} immagini, {len(manifest['files'])} file.")
    return 0


def cmd_restore(args) -> int:
    from .services.backup import inspect_backup, restore_backup

    settings = _settings(args)
    settings.ensure_dirs()
    path = Path(args.file).expanduser().resolve()
    if not path.is_file():
        print(f"File non trovato: {path}", file=sys.stderr)
        return 1
    if not args.yes:
        details = inspect_backup(path)
        print(f"Backup del {details['created_at']}: {details['photos']} immagini, {details['files']} file.")
        answer = input("Il contenuto attuale sarà sostituito. Vuoi continuare? [s/N] ").strip().lower()
        if answer not in ("s", "si", "sì", "y", "yes"):
            print("Annullato.")
            return 1
    engine, _session = _open(settings)
    try:
        result = restore_backup(settings, engine, path)
    finally:
        engine.dispose()
    _print(result)
    return 0


def cmd_export(args) -> int:
    from .services.export_import import export_data

    settings = _settings(args)
    settings.ensure_dirs()
    upgrade_database(settings)
    engine, session = _open(settings)
    try:
        kinds = [k.strip() for k in args.kinds.split(",") if k.strip()] if args.kinds else None
        payload = export_data(session, kinds)
    finally:
        session.close()
        engine.dispose()
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).expanduser().write_text(text, encoding="utf-8")
        print(args.output)
    else:
        print(text)
    return 0


def cmd_import(args) -> int:
    from .services.export_import import import_data

    settings = _settings(args)
    settings.ensure_dirs()
    upgrade_database(settings)
    path = Path(args.file).expanduser().resolve()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"File non leggibile: {exc}", file=sys.stderr)
        return 1
    engine, session = _open(settings)
    try:
        report = import_data(session, settings, payload, dry_run=args.dry_run)
    finally:
        session.close()
        engine.dispose()
    _print(report)
    return 1 if report["errors"] else 0


def cmd_reindex(args) -> int:
    from .services.entities import rebuild_search_index

    settings = _settings(args)
    settings.ensure_dirs()
    upgrade_database(settings)
    engine, session = _open(settings)
    try:
        count = rebuild_search_index(session)
    finally:
        session.close()
        engine.dispose()
    print(f"Indice ricostruito: {count} entità.")
    return 0


def cmd_status(args) -> int:
    from .modules import base as modules
    from .security import password_configured
    from .services.backup import schema_revision
    from .services.system import counts, info

    settings = _settings(args)
    settings.ensure_dirs()
    upgrade_database(settings)
    engine, session = _open(settings)
    try:
        schema = schema_revision(settings.db_path) if settings.is_sqlite else None
        dist = settings.frontend_dist or ROOT / "frontend" / "dist"
        data = info(session, settings, schema, (dist / "index.html").is_file())
        data["counts"] = counts(session)
        data["password_configured"] = password_configured(session)
        data["modules"] = [
            {"name": m["name"], "available": m["available"], "phase": m["phase"]}
            for m in modules.statuses()
        ]
    finally:
        session.close()
        engine.dispose()
    _print(data)
    return 0


def cmd_revision(args) -> int:
    """Crea una nuova migrazione (per chi modifica il modello dati)."""
    from alembic import command

    settings = _settings(args)
    settings.ensure_dirs()
    config = make_config(settings)
    if args.autogenerate:
        command.revision(config, message=args.message, autogenerate=True)
    else:
        command.revision(config, message=args.message)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="artesia", description="ARTESIA — enciclopedia personale dell'arte")
    parser.add_argument("--version", action="version", version=f"ARTESIA {__version__}")
    parser.add_argument("--data-dir", help="cartella dei dati (predefinita: data/ nel progetto)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("serve", help="avvia il server")
    p.add_argument("--host", help="indirizzo di ascolto (predefinito 127.0.0.1)")
    p.add_argument("--port", type=int, help="porta (predefinita 8000)")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("migrate", help="aggiorna lo schema del database")
    p.set_defaults(func=cmd_migrate)

    p = sub.add_parser("password", help="imposta o cambia la password di accesso")
    p.add_argument("--password", help="password (se omessa viene chiesta senza mostrarla)")
    p.set_defaults(func=cmd_password)

    p = sub.add_parser("backup", help="crea un backup completo nella cartella data/backups")
    p.set_defaults(func=cmd_backup)

    p = sub.add_parser("restore", help="ripristina un backup completo")
    p.add_argument("file")
    p.add_argument("--yes", action="store_true", help="non chiedere conferma")
    p.set_defaults(func=cmd_restore)

    p = sub.add_parser("export", help="esporta i dati in JSON")
    p.add_argument("--kinds", help="tipi da esportare, separati da virgola")
    p.add_argument("--output", help="file di destinazione")
    p.set_defaults(func=cmd_export)

    p = sub.add_parser("import", help="importa un'esportazione JSON")
    p.add_argument("file")
    p.add_argument("--dry-run", action="store_true", help="prova senza salvare")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("reindex", help="ricostruisce l'indice di ricerca")
    p.set_defaults(func=cmd_reindex)

    p = sub.add_parser("status", help="mostra lo stato dell'installazione")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("revision", help="crea una nuova migrazione dello schema")
    p.add_argument("-m", "--message", required=True)
    p.add_argument("--autogenerate", action="store_true")
    p.set_defaults(func=cmd_revision)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ApiError as exc:
        print(f"Errore: {exc.message}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
