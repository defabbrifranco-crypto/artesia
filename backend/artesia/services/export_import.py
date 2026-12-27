"""Esportazione e importazione dei dati in JSON.

L'esportazione è un documento unico con fonti, entità, relazioni, collezioni e
visite. Le entità sono identificate dal loro `uid`, così il documento può essere
reimportato più volte: le entità già presenti vengono aggiornate, le altre create.
Le immagini non sono incluse (sono nei backup completi): nell'importazione le foto
già presenti nell'archivio vengono ricollegate, le altre segnalate come mancanti.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import Settings
from ..errors import ApiError
from ..kinds import ASSERTION_STATUSES, KINDS, RELIABILITY_LEVELS, get_kind, kind_fields
from ..models import (
    Assertion,
    Collection,
    CollectionItem,
    Entity,
    Note,
    Photo,
    Relation,
    Source,
    UserEntry,
    Visit,
    VisitItem,
    utcnow,
)
from ..serialization import iso, parse_date
from ..storage import photo_path
from .entities import (
    DETAIL_MODELS,
    assign,
    build_relation,
    coerce_data,
    field_values,
    finalize,
    get_personal,
    get_tags,
    list_assertions,
    list_notes,
    list_photos,
    load_details,
    set_tags,
    source_dict,
)
from .sources import apply_source_fields

EXPORT_FORMAT = 1
EXPORT_NAME = "artesia-export"
PHOTO_FIELDS = (
    "uid",
    "original_filename",
    "sha256",
    "caption",
    "credit",
    "license",
    "is_primary",
    "taken_at",
    "mime_type",
    "width",
    "height",
    "size_bytes",
)


# --------------------------------------------------------------------------------------
# Esportazione
# --------------------------------------------------------------------------------------


def export_data(session: Session, kinds: list[str] | None = None) -> dict:
    if kinds:
        unknown = sorted(set(kinds) - set(KINDS))
        if unknown:
            raise ApiError(422, "unknown_kind", "Tipi sconosciuti: " + ", ".join(unknown))
    selected = set(kinds) if kinds else None

    all_uids = dict(session.execute(select(Entity.id, Entity.uid)).all())
    source_uids = dict(session.execute(select(Source.id, Source.uid)).all())
    entities = list(session.scalars(select(Entity).order_by(Entity.id)))
    if selected is not None:
        entities = [e for e in entities if e.kind in selected]
    details = load_details(session, entities)
    exported_ids = {e.id for e in entities}
    omitted = 0

    entity_records = []
    for entity in entities:
        values = field_values(entity, details.get(entity.id))
        for field in kind_fields(get_kind(entity.kind)):
            if field.type == "ref" and values.get(field.name) is not None:
                values[field.name] = all_uids.get(values[field.name])
        assertions = [
            {
                "field": a["field"],
                "value": a["value"],
                "status": a["status"],
                "reliability": a["reliability"],
                "note": a["note"],
                "source_uid": a["source"]["uid"] if a["source"] else None,
            }
            for a in list_assertions(session, entity.id)
        ]
        entity_records.append(
            {
                "uid": entity.uid,
                "kind": entity.kind,
                "values": values,
                "tags": get_tags(session, entity.id),
                "personal": get_personal(session, entity.id),
                "notes": [
                    {"body": n["body"], "created_at": n["created_at"]}
                    for n in list_notes(session, entity_id=entity.id)
                ],
                "assertions": assertions,
                "photos": [
                    {key: photo[key] for key in PHOTO_FIELDS}
                    for photo in list_photos(session, entity_id=entity.id)
                ],
            }
        )

    relations = []
    for relation in session.scalars(select(Relation).order_by(Relation.id)):
        if relation.source_id in exported_ids and relation.target_id in exported_ids:
            relations.append(
                {
                    "source_uid": all_uids[relation.source_id],
                    "target_uid": all_uids[relation.target_id],
                    "type": relation.type,
                    "note": relation.note,
                    "citation_uid": source_uids.get(relation.citation_id)
                    if relation.citation_id
                    else None,
                }
            )
        else:
            omitted += 1

    collections = []
    for collection in session.scalars(select(Collection).order_by(Collection.name)):
        items = []
        for item in session.scalars(
            select(CollectionItem)
            .where(CollectionItem.collection_id == collection.id)
            .order_by(CollectionItem.position, CollectionItem.id)
        ):
            if item.entity_id in exported_ids:
                items.append(
                    {"entity_uid": all_uids[item.entity_id], "note": item.note, "position": item.position}
                )
            else:
                omitted += 1
        collections.append(
            {"name": collection.name, "description": collection.description, "items": items}
        )

    visits = []
    for visit in session.scalars(select(Visit).order_by(Visit.visit_date, Visit.id)):
        items = []
        for item in session.scalars(
            select(VisitItem).where(VisitItem.visit_id == visit.id).order_by(VisitItem.position, VisitItem.id)
        ):
            if item.entity_id in exported_ids:
                items.append(
                    {"entity_uid": all_uids[item.entity_id], "note": item.note, "position": item.position}
                )
            else:
                omitted += 1
        visits.append(
            {
                "uid": visit.uid,
                "museum_uid": all_uids.get(visit.museum_id) if visit.museum_id else None,
                "museum_name": visit.museum_name,
                "place_uid": all_uids.get(visit.place_id) if visit.place_id else None,
                "city": visit.city,
                "visit_date": iso(visit.visit_date),
                "notes": visit.notes,
                "items": items,
                "entries": [
                    {"body": n["body"], "created_at": n["created_at"]}
                    for n in list_notes(session, visit_id=visit.id)
                ],
            }
        )

    return {
        "app": "ARTESIA",
        "format": EXPORT_NAME,
        "format_version": EXPORT_FORMAT,
        "exported_at": iso(utcnow()),
        "kinds": sorted(selected) if selected is not None else None,
        "omitted_references": omitted,
        "sources": [source_dict(s) for s in session.scalars(select(Source).order_by(Source.id))],
        "entities": entity_records,
        "relations": relations,
        "collections": collections,
        "visits": visits,
    }


# --------------------------------------------------------------------------------------
# Importazione
# --------------------------------------------------------------------------------------


def import_data(
    session: Session, settings: Settings, payload: dict, *, dry_run: bool = False
) -> dict:
    """Importa un'esportazione. Con `dry_run` esegue tutto e poi annulla le modifiche."""
    if (
        not isinstance(payload, dict)
        or payload.get("app") != "ARTESIA"
        or payload.get("format") != EXPORT_NAME
    ):
        raise ApiError(422, "invalid_export", "Il file non è un'esportazione di ARTESIA.")
    if payload.get("format_version") != EXPORT_FORMAT:
        raise ApiError(422, "unsupported_export", "Versione del file non supportata.")
    for section in ("sources", "entities", "relations", "collections", "visits"):
        if not isinstance(payload.get(section, []), list):
            raise ApiError(422, "invalid_export", f"La sezione «{section}» non è valida.")

    report: dict[str, Any] = {
        "dry_run": dry_run,
        "created": {},
        "updated": {},
        "skipped": {},
        "warnings": [],
        "errors": [],
    }

    def bump(bucket: str, section: str) -> None:
        report[bucket][section] = report[bucket].get(section, 0) + 1

    def error(section: str, index: int, message: str) -> None:
        report["errors"].append({"section": section, "index": index, "message": message})

    def warn(section: str, message: str, uid: str | None = None) -> None:
        report["warnings"].append({"section": section, "uid": uid, "message": message})

    # Il driver SQLite di Python apre la transazione solo alla prima scrittura: un SAVEPOINT
    # eseguito prima verrebbe salvato subito, anche con `dry_run`. La si apre qui.
    if session.get_bind().dialect.name == "sqlite":
        connection = session.connection()
        if not connection.connection.dbapi_connection.in_transaction:
            connection.exec_driver_sql("BEGIN IMMEDIATE")

    # --- fonti ---
    sources_by_uid = {s.uid: s for s in session.scalars(select(Source))}
    for index, record in enumerate(payload.get("sources", [])):
        try:
            if not isinstance(record, dict) or not record.get("uid"):
                raise ApiError(422, "invalid_record", "Record senza identificativo.")
            existing = sources_by_uid.get(record["uid"])
            created = existing is None
            # i campi di sola lettura dell'esportazione non sono modificabili
            fields = {k: v for k, v in record.items() if k not in ("id", "uid", "created_at")}
            # un record non valido non deve lasciare una fonte vuota nell'archivio
            with session.begin_nested():
                if created:
                    existing = Source(title="", uid=record["uid"])
                    session.add(existing)
                    session.flush()
                apply_source_fields(existing, fields)
        except ApiError as exc:
            error("sources", index, exc.message)
            continue
        except (TypeError, ValueError) as exc:
            error("sources", index, f"Record non valido: {exc}")
            continue
        if created:
            sources_by_uid[record["uid"]] = existing
            bump("created", "sources")
        else:
            bump("updated", "sources")

    # --- entità ---
    entity_by_uid = {e.uid: e for e in session.scalars(select(Entity))}
    id_by_uid = {e.uid: e.id for e in entity_by_uid.values()}
    pending_refs: list[tuple[Entity, str, dict, int]] = []
    imported_entities: list[tuple[Entity, int, dict, bool]] = []

    for index, record in enumerate(payload.get("entities", [])):
        try:
            if not isinstance(record, dict):
                raise ApiError(422, "invalid_record", "Record non valido.")
            uid = record.get("uid")
            kind_name = record.get("kind")
            if not uid or not kind_name:
                raise ApiError(422, "invalid_record", "Record senza identificativo o senza tipo.")
            kind = get_kind(kind_name)
            values = dict(record.get("values") or {})
            ref_names = {f.name for f in kind_fields(kind) if f.type == "ref"}
            plain = {k: v for k, v in values.items() if k not in ref_names}
            refs = {k: v for k, v in values.items() if k in ref_names}

            entity = entity_by_uid.get(uid)
            if entity is not None and entity.kind != kind.name:
                raise ApiError(
                    422, "kind_mismatch", f"L'entità esistente è di tipo {entity.kind}, non {kind.name}."
                )
            created = entity is None
            coerced = coerce_data(session, kind, plain, creating=created)
            if created:
                entity = Entity(uid=uid, kind=kind.name, name=coerced.get("name", ""), name_sort="", extra={})
                session.add(entity)
                session.flush()
                model = DETAIL_MODELS.get(kind.name)
                detail = model(entity_id=entity.id) if model is not None else None
                if detail is not None:
                    session.add(detail)
                entity_by_uid[uid] = entity
                id_by_uid[uid] = entity.id
                bump("created", "entities")
            else:
                detail = load_details(session, [entity]).get(entity.id)
                if detail is None and kind.name in DETAIL_MODELS:
                    detail = DETAIL_MODELS[kind.name](entity_id=entity.id)
                    session.add(detail)
                bump("updated", "entities")
            assign(entity, detail, coerced)
            finalize(session, entity, detail)
            pending_refs.append((entity, uid, refs, index))
            imported_entities.append((entity, index, record, created))
        except ApiError as exc:
            error("entities", index, exc.message)
        except (TypeError, ValueError) as exc:
            error("entities", index, f"Record non valido: {exc}")

    session.flush()
    for entity, uid, refs, _index in pending_refs:
        detail = load_details(session, [entity]).get(entity.id)
        fields = {f.name: f for f in kind_fields(get_kind(entity.kind))}
        resolved = {}
        for name, ref_uid in refs.items():
            target_id = id_by_uid.get(ref_uid) if ref_uid else None
            if ref_uid and target_id is None:
                warn("entities", f"Riferimento «{name}» non trovato: {ref_uid}", uid)
            elif target_id is not None and entity_by_uid[ref_uid].kind != fields[name].ref_kind:
                # un riferimento a un'entità del tipo sbagliato non viene importato
                warn("entities", f"Riferimento «{name}» a un tipo di entità errato: {ref_uid}", uid)
                target_id = None
            resolved[name] = target_id
        assign(entity, detail, resolved)
        finalize(session, entity, detail)

    # --- dati personali, fonti e foto delle entità ---
    existing_photo_uids = set(session.scalars(select(Photo.uid)))
    for entity, index, record, created in imported_entities:
        uid = entity.uid
        try:
            if isinstance(record.get("tags"), list):
                set_tags(session, entity, [str(t) for t in record["tags"]], commit=False)
            personal = record.get("personal")
            if isinstance(personal, dict):
                rating = personal.get("rating")
                if rating is not None and not (isinstance(rating, int) and 1 <= rating <= 5):
                    raise ApiError(422, "invalid_rating", "Valutazione non valida.")
                entry = session.get(UserEntry, entity.id)
                if entry is None:
                    entry = UserEntry(entity_id=entity.id)
                    session.add(entry)
                entry.rating = rating
                entry.favorite = bool(personal.get("favorite"))
                entry.seen_at = parse_date(personal.get("seen_at"))
            # appunti e informazioni: un'importazione ripetuta sostituisce quelli dell'entità
            if isinstance(record.get("notes"), list):
                if not created:
                    session.execute(delete(Note).where(Note.entity_id == entity.id))
                for note in record["notes"]:
                    body = (note.get("body") or "").strip() if isinstance(note, dict) else ""
                    if body:
                        session.add(Note(entity_id=entity.id, body=body))
            if isinstance(record.get("assertions"), list):
                if not created:
                    session.execute(delete(Assertion).where(Assertion.entity_id == entity.id))
                for assertion in record["assertions"]:
                    if not isinstance(assertion, dict):
                        continue
                    status = assertion.get("status") or "documented"
                    reliability = assertion.get("reliability") or None
                    field_name = (assertion.get("field") or "").strip()[:64]
                    value = (assertion.get("value") or "").strip()
                    if not field_name or not value:
                        raise ApiError(
                            422, "invalid_assertion", "Informazione senza campo o valore."
                        )
                    if status not in ASSERTION_STATUSES:
                        raise ApiError(422, "invalid_status", f"Statuto non valido: {status}")
                    if reliability is not None and reliability not in RELIABILITY_LEVELS:
                        raise ApiError(
                            422, "invalid_reliability", f"Affidabilità non valida: {reliability}"
                        )
                    source = sources_by_uid.get(assertion.get("source_uid"))
                    if assertion.get("source_uid") and source is None:
                        warn("entities", f"Fonte non trovata: {assertion['source_uid']}", uid)
                    session.add(
                        Assertion(
                            entity_id=entity.id,
                            field=field_name,
                            value=value,
                            source_id=source.id if source else None,
                            status=status,
                            reliability=reliability,
                            note=(assertion.get("note") or "").strip() or None,
                        )
                    )
            for photo in record.get("photos") or []:
                if not isinstance(photo, dict):
                    continue
                photo_uid = photo.get("uid")
                if photo_uid in existing_photo_uids:
                    continue
                duplicate = session.scalar(select(Photo).where(Photo.sha256 == photo.get("sha256")))
                if duplicate is not None and photo_path(settings, duplicate, "thumb").exists():
                    continue
                warn(
                    "entities",
                    f"Immagine non presente nell'archivio: {photo.get('original_filename') or photo_uid}. "
                    "Per ripristinare le foto usa un backup completo.",
                    uid,
                )
        except ApiError as exc:
            error("entities", index, exc.message)
    session.flush()

    # --- relazioni ---
    existing_relations = {
        (r.source_id, r.target_id, r.type) for r in session.scalars(select(Relation))
    }
    for index, record in enumerate(payload.get("relations", [])):
        try:
            if not isinstance(record, dict):
                raise ApiError(422, "invalid_record", "Record non valido.")
            source_id = id_by_uid.get(record.get("source_uid"))
            target_id = id_by_uid.get(record.get("target_uid"))
            if source_id is None or target_id is None:
                raise ApiError(422, "missing_entity", "Un'entità collegata non è stata trovata.")
            key = (source_id, target_id, record.get("type"))
            if key in existing_relations:
                bump("skipped", "relations")
                continue
            citation = sources_by_uid.get(record.get("citation_uid"))
            try:
                with session.begin_nested():
                    session.add(
                        build_relation(
                            session, source_id, target_id, record["type"], record.get("note"),
                            citation.id if citation else None,
                        )
                    )
            except IntegrityError:
                bump("skipped", "relations")
                continue
            existing_relations.add(key)
            bump("created", "relations")
        except ApiError as exc:
            error("relations", index, exc.message)
        except (KeyError, TypeError, ValueError) as exc:
            error("relations", index, f"Record non valido: {exc}")

    # --- collezioni ---
    for index, record in enumerate(payload.get("collections", [])):
        try:
            if not isinstance(record, dict):
                raise ApiError(422, "invalid_record", "Record non valido.")
            name = " ".join(str(record.get("name") or "").split())[:255]
            if not name:
                raise ApiError(422, "missing_name", "Collezione senza nome.")
            collection = session.scalar(
                select(Collection).where(func.lower(Collection.name) == name.lower())
            )
            if collection is None:
                collection = Collection(name=name)
                session.add(collection)
                session.flush()
                bump("created", "collections")
            else:
                bump("updated", "collections")
            collection.description = (record.get("description") or "").strip() or None
            present = {
                item.entity_id
                for item in session.scalars(
                    select(CollectionItem).where(CollectionItem.collection_id == collection.id)
                )
            }
            position = (
                session.scalar(
                    select(func.max(CollectionItem.position)).where(
                        CollectionItem.collection_id == collection.id
                    )
                )
                or 0
            )
            for item in record.get("items") or []:
                entity_id = id_by_uid.get(item.get("entity_uid")) if isinstance(item, dict) else None
                if entity_id is None:
                    warn("collections", f"Opera della collezione «{name}» non trovata.")
                    continue
                if entity_id in present:
                    bump("skipped", "collection_items")
                    continue
                position += 1
                session.add(
                    CollectionItem(
                        collection_id=collection.id,
                        entity_id=entity_id,
                        note=(item.get("note") or "").strip() or None,
                        position=position,
                    )
                )
                present.add(entity_id)
                bump("created", "collection_items")
        except ApiError as exc:
            error("collections", index, exc.message)
        except (TypeError, ValueError) as exc:
            error("collections", index, f"Record non valido: {exc}")

    # --- visite ---
    for index, record in enumerate(payload.get("visits", [])):
        try:
            if not isinstance(record, dict) or not record.get("uid"):
                raise ApiError(422, "invalid_record", "Record senza identificativo.")
            visit_date = parse_date(record.get("visit_date"))
            if visit_date is None:
                raise ApiError(422, "invalid_date", "Data della visita mancante o non valida.")
            museum_id = id_by_uid.get(record.get("museum_uid")) if record.get("museum_uid") else None
            place_id = id_by_uid.get(record.get("place_uid")) if record.get("place_uid") else None
            if record.get("museum_uid") and museum_id is None:
                warn("visits", f"Museo non trovato: {record['museum_uid']}", record["uid"])
            name = (record.get("museum_name") or "").strip()
            if museum_id is not None:
                name = session.get(Entity, museum_id).name
            if not name:
                raise ApiError(422, "missing_museum_name", "Visita senza museo.")
            visit = session.scalar(select(Visit).where(Visit.uid == record["uid"]))
            created = visit is None
            if created:
                visit = Visit(uid=record["uid"], visit_date=visit_date, museum_name=name[:255])
                session.add(visit)
                session.flush()
                bump("created", "visits")
            else:
                visit.visit_date = visit_date
                visit.museum_name = name[:255]
                bump("updated", "visits")
            visit.museum_id = museum_id
            visit.place_id = place_id
            visit.city = (record.get("city") or "").strip()[:120] or None
            visit.notes = (record.get("notes") or "").strip() or None
            present = {
                item.entity_id
                for item in session.scalars(select(VisitItem).where(VisitItem.visit_id == visit.id))
            }
            position = (
                session.scalar(
                    select(func.max(VisitItem.position)).where(VisitItem.visit_id == visit.id)
                )
                or 0
            )
            for item in record.get("items") or []:
                entity_id = id_by_uid.get(item.get("entity_uid")) if isinstance(item, dict) else None
                if entity_id is None:
                    warn("visits", f"Opera della visita «{name}» non trovata.", record["uid"])
                    continue
                if entity_id in present:
                    bump("skipped", "visit_items")
                    continue
                position += 1
                session.add(
                    VisitItem(
                        visit_id=visit.id,
                        entity_id=entity_id,
                        note=(item.get("note") or "").strip() or None,
                        position=position,
                    )
                )
                present.add(entity_id)
                bump("created", "visit_items")
            if isinstance(record.get("entries"), list):
                if not created:
                    session.execute(delete(Note).where(Note.visit_id == visit.id))
                for note in record["entries"]:
                    body = (note.get("body") or "").strip() if isinstance(note, dict) else ""
                    if body:
                        session.add(Note(visit_id=visit.id, body=body))
        except ApiError as exc:
            error("visits", index, exc.message)
        except (TypeError, ValueError, AttributeError) as exc:
            error("visits", index, f"Record non valido: {exc}")

    if dry_run:
        session.rollback()
    else:
        session.commit()
    return report
