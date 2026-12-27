"""Migrazioni dello schema del database (Alembic), avviate anche dal codice."""

from __future__ import annotations

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config

from .config import Settings

logger = logging.getLogger("artesia.migrations")

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
INI_PATH = Path(__file__).resolve().parents[1] / "alembic.ini"


def make_config(settings: Settings) -> Config:
    config = Config(str(INI_PATH)) if INI_PATH.is_file() else Config()
    config.set_main_option("script_location", MIGRATIONS_DIR.as_posix())
    # ConfigParser interpreta «%»: va raddoppiato nei valori
    url = settings.sqlalchemy_url.render_as_string(hide_password=False).replace("%", "%%")
    config.set_main_option("sqlalchemy.url", url)
    return config


def upgrade_database(settings: Settings) -> None:
    """Porta lo schema alla versione più recente."""
    command.upgrade(make_config(settings), "head")
