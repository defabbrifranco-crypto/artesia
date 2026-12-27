"""Indice full-text (FTS5) e ricerca con filtri combinabili."""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import column, func, literal_column, or_, select, table, text
from sqlalchemy.orm import Session

from .errors import ApiError
from .models import (
    Artist,
    Artwork,
    CollectionItem,
    Entity,
    EntityTag,
    Museum,
    Relation,
    Tag,
    UserEntry,
)

FTS_TABLE = "search_index"

CREATE_FTS_SQL = (
    "CREATE VIRTUAL TABLE IF NOT EXISTS search_index USING fts5("
    "title, body, kind UNINDEXED, tokenize = 'unicode61 remove_diacritics 2')"
)
DROP_FTS_SQL = "DROP TABLE IF EXISTS search_index"

# Tabella virtuale vista da SQLAlchemy: le colonne sono indicate esplicitamente
# perché SQLite non le espone tutte con lo stesso nome (rowid).
_search_index = table(FTS_TABLE, column("rowid"), column("title"), column("body"), column("kind"))

_TOKEN_RE = re.compile(r"\w+", re.UNICODE)
SORTS = ("relevance", "name", "newest", "oldest", "date")


def index_entity(session: Session, entity: Entity, body: str) -> None:
    """Inserisce o sostituisce la riga dell'entità nell'indice full-text."""
    session.execute(text("DELETE FROM search_index WHERE rowid = :id"), {"id": entity.id})
    session.execute(
        text(
            "INSERT INTO search_index(rowid, title, body, kind) "
            "VALUES (:id, :title, :body, :kind)"
        ),
        {"id": entity.id, "title": entity.name, "body": body, "kind": entity.kind},
    )


def remove_from_index(session: Session, entity_id: int) -> None:
    session.execute(text("DELETE FROM search_index WHERE rowid = :id"), {"id": entity_id})


def rebuild_index(session: Session, rows: list[tuple[Entity, str]]) -> int:
    """Ricostruisce l'indice da zero. `rows` contiene (entità, testo del corpo)."""
    session.execute(text("DELETE FROM search_index"))
    for entity, body in rows:
        index_entity(session, entity, body)
    return len(rows)


def build_match_query(query: str) -> str | None:
    """Trasforma il testo dell'utente in una query FTS5 con prefissi, unendo i termini con AND."""
    tokens = _TOKEN_RE.findall(query or "")[:16]
    if not tokens:
        return None
    return " AND ".join(f'"{token}"*' for token in tokens)


@dataclass
class SearchFilters:
    q: str | None = None
    kind: str | None = None
    artist_id: int | None = None
    museum_id: int | None = None
    movement_id: int | None = None
    period_id: int | None = None
    object_type: str | None = None
    technique: str | None = None
    place_id: int | None = None
    subject_id: int | None = None
    related_id: int | None = None
    date_from: int | None = None
    date_to: int | None = None
    tag: str | None = None
    favorite: bool | None = None
    seen: bool | None = None
    collection_id: int | None = None
    sort: str = "relevance"


def _artwork(condition):
    return select(1).where(Artwork.entity_id == Entity.id, condition).exists()


def _conditions(f: SearchFilters) -> list:
    conds: list = []
    if f.kind:
        conds.append(Entity.kind == f.kind)
    if f.artist_id is not None:
        conds.append(_artwork(Artwork.artist_id == f.artist_id))
    if f.museum_id is not None:
        conds.append(_artwork(Artwork.museum_id == f.museum_id))
    if f.movement_id is not None:
        conds.append(
            or_(
                _artwork(Artwork.movement_id == f.movement_id),
                select(1)
                .where(Artist.entity_id == Entity.id, Artist.movement_id == f.movement_id)
                .exists(),
            )
        )
    if f.period_id is not None:
        conds.append(
            or_(
                _artwork(Artwork.period_id == f.period_id),
                select(1)
                .where(Artist.entity_id == Entity.id, Artist.period_id == f.period_id)
                .exists(),
            )
        )
    if f.object_type:
        conds.append(_artwork(Artwork.object_type == f.object_type))
    if f.technique:
        like = f"%{f.technique.strip()}%"
        conds.append(_artwork(or_(Artwork.technique.ilike(like), Artwork.materials.ilike(like))))
    if f.place_id is not None:
        conds.append(
            or_(
                Entity.id == f.place_id,
                _artwork(Artwork.place_id == f.place_id),
                _artwork(
                    Artwork.museum_id.in_(
                        select(Museum.entity_id).where(Museum.place_id == f.place_id)
                    )
                ),
                select(1)
                .where(Museum.entity_id == Entity.id, Museum.place_id == f.place_id)
                .exists(),
                select(1)
                .where(
                    Artist.entity_id == Entity.id,
                    or_(Artist.birth_place_id == f.place_id, Artist.death_place_id == f.place_id),
                )
                .exists(),
            )
        )
    if f.subject_id is not None:
        conds.append(
            select(1)
            .where(
                Relation.source_id == Entity.id,
                Relation.type == "depicts",
                Relation.target_id == f.subject_id,
            )
            .exists()
        )
    if f.related_id is not None:
        conds.append(
            or_(
                select(1)
                .where(Relation.source_id == Entity.id, Relation.target_id == f.related_id)
                .exists(),
                select(1)
                .where(Relation.target_id == Entity.id, Relation.source_id == f.related_id)
                .exists(),
            )
        )
    if f.date_from is not None:
        conds.append(
            or_(
                Entity.date_end >= f.date_from,
                (Entity.date_end.is_(None)) & (Entity.date_start >= f.date_from),
            )
        )
    if f.date_to is not None:
        conds.append(
            or_(
                Entity.date_start <= f.date_to,
                (Entity.date_start.is_(None)) & (Entity.date_end <= f.date_to),
            )
        )
    if f.tag:
        # senza join: il tag è cercato per nome normalizzato e tradotto in id
        conds.append(
            select(1)
            .where(
                EntityTag.entity_id == Entity.id,
                EntityTag.tag_id.in_(select(Tag.id).where(Tag.name_lower == f.tag.strip().lower())),
            )
            .exists()
        )
    if f.favorite:
        conds.append(
            select(1)
            .where(UserEntry.entity_id == Entity.id, UserEntry.favorite.is_(True))
            .exists()
        )
    if f.seen is not None:
        seen = select(1).where(UserEntry.entity_id == Entity.id, UserEntry.seen_at.is_not(None)).exists()
        conds.append(seen if f.seen else ~seen)
    if f.collection_id is not None:
        conds.append(
            select(1)
            .where(
                CollectionItem.entity_id == Entity.id,
                CollectionItem.collection_id == f.collection_id,
            )
            .exists()
        )
    return conds


def _apply_sort(stmt, sort: str, has_match: bool):
    if sort not in SORTS:
        raise ApiError(422, "invalid_sort", f"Ordinamento non valido: {sort}")
    if sort == "relevance":
        return stmt.order_by(text("score")) if has_match else stmt.order_by(Entity.name_sort, Entity.id)
    if sort == "name":
        return stmt.order_by(Entity.name_sort, Entity.id)
    if sort == "newest":
        return stmt.order_by(Entity.created_at.desc(), Entity.id.desc())
    if sort == "oldest":
        return stmt.order_by(Entity.created_at.asc(), Entity.id.asc())
    return stmt.order_by(Entity.date_start.asc().nulls_last(), Entity.name_sort, Entity.id)


def search_entities(
    session: Session, filters: SearchFilters, *, limit: int = 50, offset: int = 0
) -> tuple[list[dict], int]:
    """Cerca entità nell'indice full-text con i filtri indicati.

    Restituisce (righe, totale). Ogni riga è un dizionario con `entity`, `score` e `snippet`.
    """
    match = build_match_query(filters.q) if filters.q else None
    conds = _conditions(filters)
    params = {"match": match} if match else {}

    if match:
        # Le funzioni ausiliarie di FTS5 vogliono il nome della tabella come primo argomento:
        # si scrive l'espressione per intero, così SQLAlchemy non prova a interpretarla.
        score = literal_column("bm25(search_index, 5.0, 1.0) AS score")
        snippet = literal_column("snippet(search_index, 1, '<mark>', '</mark>', ' … ', 14) AS snippet")
        stmt = (
            select(Entity, score, snippet)
            .join(_search_index, _search_index.c.rowid == Entity.id)
            .where(text("search_index MATCH :match"))
        )
        count_stmt = (
            select(func.count())
            .select_from(Entity)
            .join(_search_index, _search_index.c.rowid == Entity.id)
            .where(text("search_index MATCH :match"))
        )
    else:
        stmt = select(Entity)
        count_stmt = select(func.count()).select_from(Entity)

    if conds:
        stmt = stmt.where(*conds)
        count_stmt = count_stmt.where(*conds)

    total = session.scalar(count_stmt, params) or 0
    stmt = _apply_sort(stmt, filters.sort, match is not None).limit(limit).offset(offset)

    rows = []
    for row in session.execute(stmt, params).all():
        entity = row[0]
        rows.append(
            {
                "entity": entity,
                "score": float(row[1]) if match else None,
                "snippet": row[2] if match else None,
            }
        )
    return rows, total
