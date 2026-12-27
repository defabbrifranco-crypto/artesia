"""Logica di dominio delle entità: creazione, modifica, scheda, relazioni, dati personali."""

from __future__ import annotations

import math
import unicodedata
from typing import Any

from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import Settings
from ..errors import ApiError
from ..kinds import (
    ASSERTION_STATUSES,
    RELATION_TYPES,
    RELIABILITY_LEVELS,
    SECTIONS,
    FieldDef,
    KindDef,
    check_relation_kinds,
    get_kind,
    get_relation_type,
    kind_fields,
)
from ..models import (
    Artist,
    Artwork,
    Assertion,
    Collection,
    CollectionItem,
    Entity,
    EntityTag,
    Museum,
    Note,
    Photo,
    Place,
    Relation,
    Source,
    Tag,
    UserEntry,
    Visit,
    VisitItem,
)
from ..search import index_entity, rebuild_index, remove_from_index
from ..serialization import iso, parse_date
from ..storage import delete_photo_files

DETAIL_MODELS = {"artwork": Artwork, "artist": Artist, "museum": Museum, "place": Place}
MAX_TAGS = 50


def sort_key(text: str) -> str:
    """Chiave di ordinamento: maiuscole senza accenti."""
    stripped = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return stripped.upper().strip()


# --------------------------------------------------------------------------------------
# Lettura
# --------------------------------------------------------------------------------------


def get_entity(session: Session, entity_id: int) -> Entity:
    entity = session.get(Entity, entity_id)
    if entity is None:
        raise ApiError(404, "entity_not_found", "Entità non trovata.")
    return entity


def load_details(session: Session, entities: list[Entity]) -> dict[int, Any]:
    """Carica in blocco le righe di dettaglio delle entità che ne hanno una."""
    by_kind: dict[str, list[int]] = {}
    for entity in entities:
        if entity.kind in DETAIL_MODELS:
            by_kind.setdefault(entity.kind, []).append(entity.id)
    result: dict[int, Any] = {}
    for kind, ids in by_kind.items():
        model = DETAIL_MODELS[kind]
        for row in session.scalars(select(model).where(model.entity_id.in_(ids))):
            result[row.entity_id] = row
    return result


def field_values(entity: Entity, detail: Any = None) -> dict[str, Any]:
    """Tutti i valori dei campi di un'entità: comuni e specifici del tipo."""
    values: dict[str, Any] = {}
    for field in kind_fields(get_kind(entity.kind)):
        if detail is not None and hasattr(detail, field.name):
            values[field.name] = getattr(detail, field.name)
        elif hasattr(entity, field.name):
            values[field.name] = getattr(entity, field.name)
        else:
            values[field.name] = (entity.extra or {}).get(field.name)
    return values


def search_text(values: dict[str, Any]) -> str:
    return " ".join(str(v) for k, v in values.items() if k != "name" and isinstance(v, str) and v)


def resolve_refs(
    session: Session, entities: list[Entity], details: dict[int, Any]
) -> dict[int, dict[str, dict]]:
    """Per ogni entità, i riferimenti risolti: {campo: {id, name, kind}}."""
    wanted: dict[int, set[str]] = {}
    for entity in entities:
        detail = details.get(entity.id)
        for field in kind_fields(get_kind(entity.kind)):
            if field.type != "ref":
                continue
            target_id = getattr(detail, field.name, None) if detail is not None else None
            if target_id is not None:
                wanted.setdefault(target_id, set()).add(field.name)

    targets: dict[int, Entity] = {}
    if wanted:
        for target in session.scalars(select(Entity).where(Entity.id.in_(wanted))):
            targets[target.id] = target

    resolved: dict[int, dict[str, dict]] = {}
    for entity in entities:
        detail = details.get(entity.id)
        refs: dict[str, dict] = {}
        for field in kind_fields(get_kind(entity.kind)):
            if field.type != "ref":
                continue
            target_id = getattr(detail, field.name, None) if detail is not None else None
            target = targets.get(target_id) if target_id is not None else None
            if target is not None:
                refs[field.name] = {"id": target.id, "name": target.name, "kind": target.kind}
        resolved[entity.id] = refs
    return resolved


def search_body(session: Session, entity: Entity, detail: Any, refs: dict | None = None) -> str:
    """Testo dell'indice di ricerca: i campi testuali e i nomi delle entità collegate.

    I nomi delle entità collegate (autore, museo, movimento…) permettono di trovare
    un'opera cercando il nome dell'autore o del museo.
    """
    if refs is None:
        refs = resolve_refs(session, [entity], {entity.id: detail}).get(entity.id, {})
    parts = [search_text(field_values(entity, detail))]
    parts.extend(ref["name"] for ref in refs.values())
    return " ".join(part for part in parts if part)


def referencing_entities(session: Session, entity_id: int) -> list[Entity]:
    """Entità che puntano a questa con un campo di riferimento (autore, museo, luogo…)."""
    ids: set[int] = set()
    for kind_name, model in DETAIL_MODELS.items():
        columns = [
            getattr(model, field.name)
            for field in kind_fields(get_kind(kind_name))
            if field.type == "ref" and hasattr(model, field.name)
        ]
        if columns:
            ids.update(
                session.scalars(
                    select(model.entity_id).where(or_(*[column == entity_id for column in columns]))
                )
            )
    if not ids:
        return []
    return list(session.scalars(select(Entity).where(Entity.id.in_(ids))))


def reindex_entities(session: Session, entity_ids: list[int]) -> None:
    """Aggiorna l'indice delle entità indicate, se esistono ancora."""
    if not entity_ids:
        return
    for entity in session.scalars(select(Entity).where(Entity.id.in_(entity_ids))):
        detail = load_details(session, [entity]).get(entity.id)
        index_entity(session, entity, search_body(session, entity, detail))


def reindex_referencing(session: Session, entity_id: int) -> None:
    """Aggiorna l'indice delle entità che citano quella indicata, il cui nome può essere cambiato."""
    reindex_entities(session, [entity.id for entity in referencing_entities(session, entity_id)])


def briefs(session: Session, entities: list[Entity]) -> list[dict]:
    """Rappresentazione sintetica di una lista di entità, per elenchi e ricerca."""
    if not entities:
        return []
    ids = [e.id for e in entities]
    details = load_details(session, entities)
    refs = resolve_refs(session, entities, details)

    photo_ids: dict[int, int] = {}
    photo_counts: dict[int, int] = {}
    photo_query = (
        select(Photo.entity_id, Photo.id)
        .where(Photo.entity_id.in_(ids))
        .order_by(Photo.is_primary.desc(), Photo.id)
    )
    for entity_id, photo_id in session.execute(photo_query):
        photo_counts[entity_id] = photo_counts.get(entity_id, 0) + 1
        photo_ids.setdefault(entity_id, photo_id)

    tags: dict[int, list[str]] = {}
    tag_query = (
        select(EntityTag.entity_id, Tag.name)
        .join(Tag, Tag.id == EntityTag.tag_id)
        .where(EntityTag.entity_id.in_(ids))
        .order_by(Tag.name)
    )
    for entity_id, tag_name in session.execute(tag_query):
        tags.setdefault(entity_id, []).append(tag_name)

    personal = {
        row.entity_id: row
        for row in session.scalars(select(UserEntry).where(UserEntry.entity_id.in_(ids)))
    }

    result = []
    for entity in entities:
        entry = personal.get(entity.id)
        result.append(
            {
                "id": entity.id,
                "uid": entity.uid,
                "kind": entity.kind,
                "name": entity.name,
                "summary": entity.summary,
                "date_label": entity.date_label,
                "date_start": entity.date_start,
                "date_end": entity.date_end,
                "created_at": iso(entity.created_at),
                "updated_at": iso(entity.updated_at),
                "refs": refs.get(entity.id, {}),
                "photo_id": photo_ids.get(entity.id),
                "photo_count": photo_counts.get(entity.id, 0),
                "tags": tags.get(entity.id, []),
                "personal": {
                    "rating": entry.rating if entry else None,
                    "favorite": bool(entry.favorite) if entry else False,
                    "seen_at": iso(entry.seen_at) if entry else None,
                },
            }
        )
    return result


def photo_dict(photo: Photo) -> dict:
    base = f"/api/photos/{photo.id}/image?variant="
    return {
        "id": photo.id,
        "uid": photo.uid,
        "entity_id": photo.entity_id,
        "visit_id": photo.visit_id,
        "original_filename": photo.original_filename,
        "mime_type": photo.mime_type,
        "width": photo.width,
        "height": photo.height,
        "size_bytes": photo.size_bytes,
        "sha256": photo.sha256,
        "caption": photo.caption,
        "credit": photo.credit,
        "license": photo.license,
        "is_primary": bool(photo.is_primary),
        "taken_at": iso(photo.taken_at),
        "created_at": iso(photo.created_at),
        "urls": {
            "thumb": base + "thumb",
            "large": base + "large",
            "original": base + "original",
        },
    }


def list_photos(session: Session, *, entity_id: int | None = None, visit_id: int | None = None) -> list[dict]:
    query = select(Photo).order_by(Photo.is_primary.desc(), Photo.id)
    if entity_id is not None:
        query = query.where(Photo.entity_id == entity_id)
    if visit_id is not None:
        query = query.where(Photo.visit_id == visit_id)
    return [photo_dict(p) for p in session.scalars(query)]


def list_relations(session: Session, entity_id: int) -> list[dict]:
    """Relazioni di un'entità, raggruppate per tipo e direzione."""
    query = (
        select(Relation, Entity)
        .join(
            Entity,
            or_(
                (Entity.id == Relation.target_id) & (Relation.source_id == entity_id),
                (Entity.id == Relation.source_id) & (Relation.target_id == entity_id),
            ),
        )
        .where(or_(Relation.source_id == entity_id, Relation.target_id == entity_id))
        .order_by(Entity.name_sort, Entity.id, Relation.id)
    )
    rows = session.execute(query).all()
    if not rows:
        return []

    others = [row[1] for row in rows]
    other_briefs = {b["id"]: b for b in briefs(session, others)}
    citation_ids = {row[0].citation_id for row in rows if row[0].citation_id is not None}
    citations: dict[int, Source] = {}
    if citation_ids:
        citations = {s.id: s for s in session.scalars(select(Source).where(Source.id.in_(citation_ids)))}

    groups: dict[tuple[str, str], dict] = {}
    for relation, other in rows:
        definition = RELATION_TYPES.get(relation.type)
        if definition is None:  # tipo fuori registro: non dovrebbe accadere
            continue
        outgoing = relation.source_id == entity_id
        direction = "both" if definition.symmetric else ("out" if outgoing else "in")
        label = definition.label if outgoing else definition.inverse_label
        key = (relation.type, direction)
        group = groups.setdefault(
            key,
            {
                "type": relation.type,
                "direction": direction,
                "label": label,
                "symmetric": definition.symmetric,
                "items": [],
            },
        )
        citation = citations.get(relation.citation_id) if relation.citation_id else None
        group["items"].append(
            {
                "relation_id": relation.id,
                "entity": other_briefs[other.id],
                "note": relation.note,
                "citation": {"id": citation.id, "title": citation.title} if citation else None,
            }
        )
    return list(groups.values())


def entity_detail(session: Session, entity_id: int) -> dict:
    """Scheda completa di un'entità."""
    entity = get_entity(session, entity_id)
    kind = get_kind(entity.kind)
    detail = load_details(session, [entity]).get(entity.id)
    values = field_values(entity, detail)
    refs = resolve_refs(session, [entity], {entity.id: detail}).get(entity.id, {})

    sections = []
    for section_key, section_label in SECTIONS.items():
        fields = []
        for field in kind_fields(kind):
            if field.section != section_key:
                continue
            fields.append(
                {
                    "name": field.name,
                    "label": kind.name_label if field.name == "name" else field.label,
                    "type": field.type,
                    "value": values.get(field.name),
                    "ref": refs.get(field.name),
                    "options": list(field.options),
                    "placeholder": field.placeholder,
                    "required": field.required,
                }
            )
        if fields:
            sections.append({"key": section_key, "label": section_label, "fields": fields})

    visits = session.scalars(
        select(Visit)
        .join(VisitItem, VisitItem.visit_id == Visit.id)
        .where(VisitItem.entity_id == entity_id)
        .order_by(Visit.visit_date.desc(), Visit.id.desc())
    )
    collections = session.scalars(
        select(Collection)
        .join(CollectionItem, CollectionItem.collection_id == Collection.id)
        .where(CollectionItem.entity_id == entity_id)
        .order_by(Collection.name)
    )

    payload = briefs(session, [entity])[0]
    payload.update(
        {
            "kind_label": kind.label,
            "sections": sections,
            "photos": list_photos(session, entity_id=entity_id),
            "relations": list_relations(session, entity_id),
            "notes": list_notes(session, entity_id=entity_id),
            "assertions": list_assertions(session, entity_id),
            "visits": [
                {
                    "id": v.id,
                    "museum_name": v.museum_name,
                    "city": v.city,
                    "visit_date": iso(v.visit_date),
                }
                for v in visits
            ],
            "collections": [{"id": c.id, "name": c.name} for c in collections],
        }
    )
    return payload


# --------------------------------------------------------------------------------------
# Validazione e scrittura
# --------------------------------------------------------------------------------------


def coerce_field(session: Session, field: FieldDef, raw: Any) -> Any:
    """Converte e valida il valore di un campo. Restituisce None per i campi vuoti."""
    if field.type == "bool":
        if raw is None:
            return None
        if isinstance(raw, bool):
            return raw
        if isinstance(raw, str) and raw.lower() in ("true", "false", "1", "0"):
            return raw.lower() in ("true", "1")
        raise ApiError(422, "invalid_field", f"«{field.label}» deve essere vero o falso.")
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    if field.type in ("text", "longtext"):
        return str(raw).strip()
    if field.type == "url":
        text = str(raw).strip()
        if not text.startswith(("http://", "https://")):
            raise ApiError(
                422, "invalid_field", f"«{field.label}» deve iniziare con http:// o https://."
            )
        return text
    if field.type == "year":
        try:
            value = int(str(raw).strip())
        except ValueError:
            raise ApiError(422, "invalid_field", f"«{field.label}» deve essere un anno.") from None
        if not -10000 <= value <= 2200:
            raise ApiError(422, "invalid_field", f"«{field.label}» non è un anno valido.")
        return value
    if field.type == "number":
        try:
            value = float(raw)
        except (TypeError, ValueError):
            raise ApiError(422, "invalid_field", f"«{field.label}» deve essere un numero.") from None
        if not math.isfinite(value):
            raise ApiError(422, "invalid_field", f"«{field.label}» deve essere un numero finito.")
        if field.name == "latitude" and not -90 <= value <= 90:
            raise ApiError(422, "invalid_field", "La latitudine deve essere compresa fra -90 e 90.")
        if field.name == "longitude" and not -180 <= value <= 180:
            raise ApiError(422, "invalid_field", "La longitudine deve essere compresa fra -180 e 180.")
        return value
    if field.type == "select":
        text = str(raw).strip()
        if text not in field.options:
            raise ApiError(422, "invalid_field", f"«{field.label}»: valore non ammesso («{text}»).")
        return text
    if field.type == "ref":
        try:
            ref_id = int(raw)
        except (TypeError, ValueError):
            raise ApiError(422, "invalid_field", f"«{field.label}»: riferimento non valido.") from None
        target = session.get(Entity, ref_id)
        if target is None or target.kind != field.ref_kind:
            raise ApiError(422, "invalid_reference", f"«{field.label}»: riferimento non valido.")
        return ref_id
    raise ApiError(500, "unknown_field_type", f"Tipo di campo non gestito: {field.type}")


def coerce_data(session: Session, kind: KindDef, data: dict[str, Any], *, creating: bool) -> dict[str, Any]:
    """Valida un dizionario di campi per un tipo di entità e restituisce i valori convertiti."""
    fields = {f.name: f for f in kind_fields(kind)}
    unknown = sorted(set(data) - set(fields))
    if unknown:
        raise ApiError(
            422, "unknown_field", "Campi sconosciuti: " + ", ".join(unknown), {"fields": unknown}
        )
    values: dict[str, Any] = {}
    errors: list[dict] = []
    for name, raw in data.items():
        try:
            values[name] = coerce_field(session, fields[name], raw)
        except ApiError as exc:
            errors.append({"field": name, "message": exc.message})
    if errors:
        raise ApiError(422, "invalid_data", "Alcuni campi non sono validi.", errors)
    if (creating or "name" in data) and not (values.get("name") or "").strip():
        raise ApiError(422, "missing_name", f"«{kind.name_label}» è obbligatorio.")
    return values


def assign(entity: Entity, detail: Any, values: dict[str, Any]) -> None:
    for name, value in values.items():
        if detail is not None and hasattr(detail, name):
            setattr(detail, name, value)
        elif hasattr(entity, name):
            setattr(entity, name, value)
        else:
            extra = dict(entity.extra or {})
            if value is None:
                extra.pop(name, None)
            else:
                extra[name] = value
            entity.extra = extra


def finalize(session: Session, entity: Entity, detail: Any) -> None:
    """Normalizza i campi derivati e aggiorna l'indice di ricerca."""
    entity.name = entity.name.strip()
    if isinstance(detail, Artist):
        entity.name_sort = sort_key(detail.sort_name or entity.name)
        entity.date_start = detail.birth_year
        entity.date_end = detail.death_year
        birth = detail.birth_label or (str(detail.birth_year) if detail.birth_year else None)
        death = detail.death_label or (str(detail.death_year) if detail.death_year else None)
        entity.date_label = f"{birth} – {death}" if birth and death else (birth or death)
    else:
        entity.name_sort = sort_key(entity.name)
    index_entity(session, entity, search_body(session, entity, detail))


def create_entity(
    session: Session, kind_name: str, data: dict[str, Any], tags: list[str] | None = None
) -> Entity:
    kind = get_kind(kind_name)
    values = coerce_data(session, kind, data, creating=True)
    entity = Entity(kind=kind.name, name=values.get("name", ""), name_sort="", extra={})
    session.add(entity)
    session.flush()
    detail = None
    model = DETAIL_MODELS.get(kind.name)
    if model is not None:
        detail = model(entity_id=entity.id)
        session.add(detail)
    assign(entity, detail, values)
    finalize(session, entity, detail)
    if tags is not None:
        set_tags(session, entity, tags, commit=False)
    session.commit()
    return entity


def update_entity(
    session: Session, entity_id: int, data: dict[str, Any], tags: list[str] | None = None
) -> Entity:
    entity = get_entity(session, entity_id)
    kind = get_kind(entity.kind)
    values = coerce_data(session, kind, data, creating=False)
    detail = load_details(session, [entity]).get(entity.id)
    if detail is None and entity.kind in DETAIL_MODELS:
        detail = DETAIL_MODELS[entity.kind](entity_id=entity.id)
        session.add(detail)
    previous_name = entity.name
    assign(entity, detail, values)
    finalize(session, entity, detail)
    if tags is not None:
        set_tags(session, entity, tags, commit=False)
    session.commit()
    if entity.name != previous_name:
        reindex_referencing(session, entity.id)
        session.commit()
    return entity


def delete_entity(session: Session, settings: Settings, entity_id: int) -> None:
    entity = get_entity(session, entity_id)
    photo_ids = list(session.scalars(select(Photo.id).where(Photo.entity_id == entity_id)))
    # Le entità che citano questa vanno reindicizzate dopo l'eliminazione: il nome
    # rimasto nel loro indice non esiste più. Gli id si raccolgono prima, perché poi
    # il database azzera i riferimenti.
    referencing_ids = [other.id for other in referencing_entities(session, entity_id)]
    remove_from_index(session, entity_id)
    session.delete(entity)
    session.flush()  # i legami ai tag sono rimossi dal database: la pulizia ora li vede
    prune_tags(session)
    session.commit()
    # gli oggetti in memoria possono avere ancora il riferimento vecchio: si rileggono dal database
    session.expire_all()
    reindex_entities(session, referencing_ids)
    session.commit()
    for photo_id in photo_ids:
        delete_photo_files(settings, photo_id)


def rebuild_search_index(session: Session) -> int:
    """Ricostruisce l'indice full-text da tutte le entità presenti."""
    entities = list(session.scalars(select(Entity)))
    details = load_details(session, entities)
    refs = resolve_refs(session, entities, details)
    rows = [
        (e, search_body(session, e, details.get(e.id), refs.get(e.id, {}))) for e in entities
    ]
    count = rebuild_index(session, rows)
    session.commit()
    return count


# --------------------------------------------------------------------------------------
# Relazioni
# --------------------------------------------------------------------------------------


def build_relation(
    session: Session,
    source_id: int,
    target_id: int,
    relation_type: str,
    note: str | None = None,
    citation_id: int | None = None,
) -> Relation:
    """Valida una relazione e restituisce l'oggetto, senza aggiungerlo alla sessione."""
    source = get_entity(session, source_id)
    target = get_entity(session, target_id)
    if source_id == target_id:
        raise ApiError(422, "invalid_relation", "Un'entità non può essere collegata a sé stessa.")
    definition = get_relation_type(relation_type)
    check_relation_kinds(definition, source.kind, target.kind)
    if citation_id is not None and session.get(Source, citation_id) is None:
        raise ApiError(422, "invalid_reference", "La fonte citata non esiste.")

    mirror = (
        (Relation.target_id == source_id) & (Relation.source_id == target_id)
        if definition.symmetric
        else (Relation.target_id == source_id)
        & (Relation.source_id == target_id)
        & (Relation.type == definition.inverse)
    )
    if session.scalar(select(Relation.id).where(mirror)):
        raise ApiError(409, "duplicate_relation", "La relazione esiste già nella direzione opposta.")

    return Relation(
        source_id=source_id,
        target_id=target_id,
        type=relation_type,
        note=(note or "").strip() or None,
        citation_id=citation_id,
    )


def add_relation(
    session: Session,
    source_id: int,
    target_id: int,
    relation_type: str,
    note: str | None = None,
    citation_id: int | None = None,
) -> Relation:
    relation = build_relation(session, source_id, target_id, relation_type, note, citation_id)
    session.add(relation)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise ApiError(409, "duplicate_relation", "La relazione esiste già.") from None
    return relation


def delete_relation(session: Session, relation_id: int) -> None:
    relation = session.get(Relation, relation_id)
    if relation is None:
        raise ApiError(404, "relation_not_found", "Relazione non trovata.")
    session.delete(relation)
    session.commit()


# --------------------------------------------------------------------------------------
# Dati personali: tag, appunti, voto, preferito, data in cui l'opera è stata vista
# --------------------------------------------------------------------------------------


def get_tags(session: Session, entity_id: int) -> list[str]:
    query = (
        select(Tag.name)
        .join(EntityTag, EntityTag.tag_id == Tag.id)
        .where(EntityTag.entity_id == entity_id)
        .order_by(Tag.name)
    )
    return list(session.scalars(query))


def prune_tags(session: Session) -> None:
    session.execute(
        delete(Tag).where(~select(EntityTag.tag_id).where(EntityTag.tag_id == Tag.id).exists())
    )


def set_tags(session: Session, entity: Entity, names: list[str], *, commit: bool = True) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for name in names:
        tag = " ".join(str(name).split())[:64]
        if tag and tag.lower() not in seen:
            seen.add(tag.lower())
            cleaned.append(tag)
    if len(cleaned) > MAX_TAGS:
        raise ApiError(422, "too_many_tags", f"È consentito un massimo di {MAX_TAGS} tag.")

    existing = {
        tag.name_lower: tag
        for tag in session.scalars(select(Tag).where(Tag.name_lower.in_(seen)))
    } if seen else {}
    tag_ids = []
    for tag_name in cleaned:
        tag = existing.get(tag_name.lower())
        if tag is None:
            tag = Tag(name=tag_name, name_lower=tag_name.lower())
            session.add(tag)
            session.flush()
            existing[tag_name.lower()] = tag
        tag_ids.append(tag.id)

    session.execute(delete(EntityTag).where(EntityTag.entity_id == entity.id))
    for tag_id in tag_ids:
        session.add(EntityTag(entity_id=entity.id, tag_id=tag_id))
    # i nuovi legami devono essere scritti prima della pulizia, altrimenti i tag appena
    # creati risulterebbero inutilizzati e verrebbero eliminati
    session.flush()
    prune_tags(session)
    if commit:
        session.commit()
    return cleaned


def _note_dict(note: Note) -> dict:
    return {
        "id": note.id,
        "entity_id": note.entity_id,
        "visit_id": note.visit_id,
        "body": note.body,
        "created_at": iso(note.created_at),
        "updated_at": iso(note.updated_at),
    }


def list_notes(
    session: Session, *, entity_id: int | None = None, visit_id: int | None = None
) -> list[dict]:
    query = select(Note).order_by(Note.created_at.desc(), Note.id.desc())
    if entity_id is not None:
        query = query.where(Note.entity_id == entity_id)
    if visit_id is not None:
        query = query.where(Note.visit_id == visit_id)
    return [_note_dict(n) for n in session.scalars(query)]


def add_note(
    session: Session, body: str, *, entity_id: int | None = None, visit_id: int | None = None
) -> dict:
    text = body.strip()
    if not text:
        raise ApiError(422, "empty_note", "L'appunto è vuoto.")
    if entity_id is not None:
        get_entity(session, entity_id)
    if visit_id is not None and session.get(Visit, visit_id) is None:
        raise ApiError(404, "visit_not_found", "Visita non trovata.")
    note = Note(entity_id=entity_id, visit_id=visit_id, body=text)
    session.add(note)
    session.commit()
    return _note_dict(note)


def update_note(session: Session, note_id: int, body: str) -> dict:
    note = session.get(Note, note_id)
    if note is None:
        raise ApiError(404, "note_not_found", "Appunto non trovato.")
    text = body.strip()
    if not text:
        raise ApiError(422, "empty_note", "L'appunto è vuoto.")
    note.body = text
    session.commit()
    return _note_dict(note)


def delete_note(session: Session, note_id: int) -> None:
    note = session.get(Note, note_id)
    if note is None:
        raise ApiError(404, "note_not_found", "Appunto non trovato.")
    session.delete(note)
    session.commit()


def get_personal(session: Session, entity_id: int) -> dict:
    entry = session.get(UserEntry, entity_id)
    return {
        "rating": entry.rating if entry else None,
        "favorite": bool(entry.favorite) if entry else False,
        "seen_at": iso(entry.seen_at) if entry else None,
    }


def set_personal(
    session: Session,
    entity_id: int,
    *,
    rating: int | None,
    favorite: bool,
    seen_at: Any,
) -> dict:
    get_entity(session, entity_id)
    if rating is not None and not 1 <= rating <= 5:
        raise ApiError(422, "invalid_rating", "La valutazione deve essere compresa fra 1 e 5.")
    entry = session.get(UserEntry, entity_id)
    if entry is None:
        entry = UserEntry(entity_id=entity_id)
        session.add(entry)
    entry.rating = rating
    entry.favorite = favorite
    entry.seen_at = parse_date(seen_at)
    session.commit()
    return get_personal(session, entity_id)


def mark_seen(session: Session, entity_id: int, when: Any) -> None:
    """Registra la data in cui l'opera è stata incontrata, senza sovrascrivere quella esistente."""
    seen = parse_date(when)
    if seen is None:
        return
    entry = session.get(UserEntry, entity_id)
    if entry is None:
        session.add(UserEntry(entity_id=entity_id, seen_at=seen))
    elif entry.seen_at is None:
        entry.seen_at = seen


# --------------------------------------------------------------------------------------
# Fonti e informazioni con statuto
# --------------------------------------------------------------------------------------


def source_dict(source: Source) -> dict:
    return {
        "id": source.id,
        "uid": source.uid,
        "title": source.title,
        "author": source.author,
        "publisher": source.publisher,
        "year": source.year,
        "url": source.url,
        "accessed_at": iso(source.accessed_at),
        "source_type": source.source_type,
        "catalog_id": source.catalog_id,
        "reliability": source.reliability,
        "license": source.license,
        "notes": source.notes,
        "created_at": iso(source.created_at),
    }


def list_assertions(session: Session, entity_id: int) -> list[dict]:
    rows = session.execute(
        select(Assertion, Source)
        .outerjoin(Source, Source.id == Assertion.source_id)
        .where(Assertion.entity_id == entity_id)
        .order_by(Assertion.id)
    )
    return [
        {
            "id": assertion.id,
            "field": assertion.field,
            "value": assertion.value,
            "status": assertion.status,
            "reliability": assertion.reliability,
            "note": assertion.note,
            "source": source_dict(source) if source else None,
            "created_at": iso(assertion.created_at),
        }
        for assertion, source in rows
    ]


def add_assertion(
    session: Session,
    entity_id: int,
    *,
    field: str,
    value: str,
    source_id: int | None = None,
    status: str = "documented",
    reliability: str | None = None,
    note: str | None = None,
) -> dict:
    get_entity(session, entity_id)
    field_name = field.strip()[:64]
    text = value.strip()
    if not field_name or not text:
        raise ApiError(422, "invalid_assertion", "Il campo e il valore sono obbligatori.")
    if status not in ASSERTION_STATUSES:
        raise ApiError(422, "invalid_status", f"Statuto non valido: {status}")
    if reliability is not None and reliability not in RELIABILITY_LEVELS:
        raise ApiError(422, "invalid_reliability", f"Affidabilità non valida: {reliability}")
    if source_id is not None and session.get(Source, source_id) is None:
        raise ApiError(422, "invalid_reference", "La fonte indicata non esiste.")
    session.add(
        Assertion(
            entity_id=entity_id,
            field=field_name,
            value=text,
            source_id=source_id,
            status=status,
            reliability=reliability,
            note=(note or "").strip() or None,
        )
    )
    session.commit()
    return list_assertions(session, entity_id)[-1]


def delete_assertion(session: Session, assertion_id: int) -> None:
    assertion = session.get(Assertion, assertion_id)
    if assertion is None:
        raise ApiError(404, "assertion_not_found", "Informazione non trovata.")
    session.delete(assertion)
    session.commit()
