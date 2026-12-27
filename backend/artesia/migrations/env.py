"""Ambiente di esecuzione delle migrazioni."""

from __future__ import annotations

from alembic import context
from sqlalchemy import create_engine, pool

from artesia.db import Base
from artesia.models import *  # noqa: F403  (registra tutti i modelli nei metadati)
from artesia.search import FTS_TABLE

config = context.config
target_metadata = Base.metadata

# la tabella virtuale dell'indice full-text non fa parte dei metadati: va esclusa
# dal confronto, altrimenti l'autogenerazione proporrebbe di eliminarla
EXCLUDED_TABLES = {FTS_TABLE, "alembic_version"}


def include_object(obj, name, _type, _reflected, _compare_to) -> bool:
    return name not in EXCLUDED_TABLES and not name.startswith(FTS_TABLE)


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    url = config.get_main_option("sqlalchemy.url")
    connectable = create_engine(url, poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()
    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
