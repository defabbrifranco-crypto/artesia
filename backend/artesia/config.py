"""Impostazioni dell'applicazione: valori predefiniti, file config.toml, variabili d'ambiente."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, replace
from pathlib import Path

from sqlalchemy.engine import URL, make_url

# backend/artesia/config.py -> parents[2] è la cartella del progetto
ROOT = Path(__file__).resolve().parents[2]
CONFIG_FILE = ROOT / "config.toml"

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    host: str = "127.0.0.1"
    port: int = 8000
    database_url: str | None = None
    log_level: str = "INFO"
    max_upload_mb: int = 25
    session_days: int = 30
    frontend_dist: Path | None = None

    @property
    def db_path(self) -> Path:
        return self.data_dir / "db" / "artesia.sqlite3"

    @property
    def photos_dir(self) -> Path:
        return self.data_dir / "photos"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def tmp_dir(self) -> Path:
        return self.data_dir / "tmp"

    @property
    def sqlalchemy_url(self) -> URL:
        if self.database_url:
            return make_url(self.database_url)
        return URL.create("sqlite", database=self.db_path.as_posix())

    @property
    def is_sqlite(self) -> bool:
        return self.sqlalchemy_url.get_backend_name() == "sqlite"

    @property
    def exposed_on_network(self) -> bool:
        return self.host not in LOOPBACK_HOSTS

    def ensure_dirs(self) -> None:
        for path in (self.db_path.parent, self.photos_dir, self.backups_dir, self.logs_dir, self.tmp_dir):
            path.mkdir(parents=True, exist_ok=True)

    def with_overrides(self, **kwargs) -> Settings:
        return replace(self, **kwargs)


def load_settings(config_file: Path | None = None) -> Settings:
    """Costruisce le impostazioni: predefiniti < config.toml < variabili d'ambiente."""
    file_values: dict = {}
    path = config_file or CONFIG_FILE
    if path.is_file():
        with path.open("rb") as fh:
            file_values = tomllib.load(fh).get("artesia", {})

    def pick(key: str, env: str, cast=str):
        if env in os.environ and os.environ[env] != "":
            return cast(os.environ[env])
        if key in file_values:
            return cast(file_values[key])
        return None

    data_dir = Path(pick("data_dir", "ARTESIA_DATA_DIR") or (ROOT / "data")).expanduser()
    settings = Settings(
        data_dir=data_dir,
        host=pick("host", "ARTESIA_HOST") or "127.0.0.1",
        port=pick("port", "ARTESIA_PORT", int) or 8000,
        database_url=pick("database_url", "ARTESIA_DATABASE_URL"),
        log_level=(pick("log_level", "ARTESIA_LOG_LEVEL") or "INFO").upper(),
        max_upload_mb=pick("max_upload_mb", "ARTESIA_MAX_UPLOAD_MB", int) or 25,
        session_days=pick("session_days", "ARTESIA_SESSION_DAYS", int) or 30,
    )
    dist = ROOT / "frontend" / "dist"
    return replace(settings, frontend_dist=dist if dist.is_dir() else None)
