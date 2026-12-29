"""Esportazione e importazione dei dati in JSON.

L'esportazione è un documento unico con fonti, entità, relazioni, collezioni e
visite. Le entità sono identificate dal loro `uid`, così il documento può essere
reimportato più volte: le entità già presenti vengono aggiornate, le altre create.

Il documento JSON non contiene le immagini. L'archivio ZIP (`artesia-export.json` più
la cartella `photos/`) sì: è il formato con cui PC e telefono si scambiano i dati.

Un file con `"origin": "phone"` è una raccolta fatta sul campo: l'importazione non
cancella e non svuota mai nulla di ciò che è già nell'archivio. Voto, preferito, dati di
una visita e dati di una scheda nata sul telefono cambiano solo se la modifica fatta sul
telefono è la più recente; gli appunti diversi si affiancano, non si sostituiscono.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import Settings
from ..errors import ApiError
from ..kinds import ASSERTION_STATUSES, KINDS, RELIABILITY_LEVELS, get_kind, kind_fields
from ..models import (
    Artwork,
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
from ..storage import photo_path, save_photo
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
    sort_key,
    source_dict,
)
from .sources import apply_source_fields

EXPORT_FORMAT = 1
EXPORT_NAME = "artesia-export"
DATA_ENTRY = "artesia-export.json"
UID_PATTERN = re.compile(r"[0-9a-f]{32}")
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
    visit_uids = dict(session.execute(select(Visit.id, Visit.uid)).all())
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
        personal = get_personal(session, entity.id)
        entry = session.get(UserEntry, entity.id)
        if entry is not None:
            personal["updated_at"] = iso(entry.updated_at)
        entity_records.append(
            {
                "uid": entity.uid,
                "kind": entity.kind,
                "updated_at": iso(entity.updated_at),
                "values": values,
                "tags": get_tags(session, entity.id),
                "personal": personal,
                "notes": [
                    {"body": n["body"], "created_at": n["created_at"]}
                    for n in list_notes(session, entity_id=entity.id)
                ],
                "assertions": assertions,
                "photos": [
                    _photo_record(photo, visit_uids) for photo in list_photos(session, entity_id=entity.id)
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
                "updated_at": iso(visit.updated_at),
                "items": items,
                # le foto della visita che non sono anche di un'opera
                "photos": [
                    _photo_record(photo, visit_uids)
                    for photo in list_photos(session, visit_id=visit.id)
                    if photo["entity_id"] is None
                ],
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


def _photo_record(photo: dict, visit_uids: dict[int, str]) -> dict:
    record = {key: photo[key] for key in PHOTO_FIELDS}
    if photo["visit_id"] is not None:
        record["visit_uid"] = visit_uids.get(photo["visit_id"])
    return record


def export_archive(
    session: Session, settings: Settings, target: Path, kinds: list[str] | None = None
) -> None:
    """Scrive in `target` uno ZIP con i dati e le immagini ridotte (per il telefono)."""
    payload = export_data(session, kinds)
    payload["origin"] = "pc"
    photos = {p.uid: p for p in session.scalars(select(Photo))}
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for owner in [*payload["entities"], *payload["visits"]]:
            for record in owner["photos"]:
                path = photo_path(settings, photos[record["uid"]], "large")
                if path.is_file():
                    record["file"] = f"photos/{record['uid']}.jpg"
                    archive.write(path, record["file"], compress_type=zipfile.ZIP_STORED)
        archive.writestr(DATA_ENTRY, json.dumps(payload, ensure_ascii=False, default=str))


# --------------------------------------------------------------------------------------
# Importazione
# --------------------------------------------------------------------------------------


def _instant(value: Any) -> datetime | None:
    """Un orario ISO 8601 come orario UTC senza fuso, per i confronti con l'archivio."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.astimezone(UTC).replace(tzinfo=None) if parsed.tzinfo else parsed


def _name_key(name: Any) -> str:
    return " ".join(sort_key(str(name or "")).split())


def _is_newer(value: Any, stored: datetime) -> bool:
    moment = _instant(value)
    return moment is not None and moment > stored


def _merge_text(stored: str | None, incoming: Any) -> str | None:
    """Unisce due versioni di un appunto senza perdere nulla."""
    old, new = (stored or "").strip(), str(incoming or "").strip()
    if not new or new in old:
        return stored
    if old in new:
        return new
    return f"{old}\n\n{new}"


def _phone_personal(entry: UserEntry, phone: dict, *, seen_before: bool) -> dict:
    """Voto, preferito e data quando arrivano dal telefono e sul PC ci sono già.

    Un voto vuoto o un preferito spento non cancellano quelli del PC, e un valore diverso
    sostituisce quello del PC solo se è più recente. `seen_before` dice se il telefono
    conosceva la scheda del PC quando ha cambiato la data.
    """
    newer = _is_newer(phone.get("updated_at"), entry.updated_at)
    merged = {"rating": entry.rating, "favorite": entry.favorite, "seen_at": iso(entry.seen_at)}
    if phone.get("rating") is not None and (entry.rating is None or newer):
        merged["rating"] = phone["rating"]
    if phone.get("favorite") and newer:
        merged["favorite"] = True
    if phone.get("seen_at") and (entry.seen_at is None or (newer and seen_before)):
        merged["seen_at"] = phone["seen_at"]
    return merged


class _Matcher:
    """Ritrova una scheda creata sul telefono che nell'archivio esiste già con un altro `uid`.

    Si confronta il nome senza maiuscole né accenti. Per le opere serve anche lo stesso
    autore: due «Madonna col Bambino» senza autore restano due opere distinte.
    """

    def __init__(self, session: Session, entities: list[Entity]) -> None:
        self.session = session
        self.by_name: dict[tuple[str, str], list[Entity]] = {}
        self.artist_of = dict(session.execute(select(Artwork.entity_id, Artwork.artist_id)).all())
        for entity in entities:
            self.add(entity)

    def add(self, entity: Entity, artist_id: int | None = None) -> None:
        self.by_name.setdefault((entity.kind, _name_key(entity.name)), []).append(entity)
        if artist_id is not None:
            self.artist_of[entity.id] = artist_id

    def find(
        self, kind: str, name: Any, *, artist_id: int | None = None, city: Any = None
    ) -> Entity | None:
        found = self.by_name.get((kind, _name_key(name)), [])
        if kind == "artwork":
            found = [e for e in found if artist_id is not None and self.artist_of.get(e.id) == artist_id]
        if kind == "museum" and city:
            details = load_details(self.session, found)
            found = [
                e
                for e in found
                if _name_key(getattr(details.get(e.id), "city", None) or (e.extra or {}).get("city"))
                in ("", _name_key(city))
            ]
        return found[0] if found else None


def import_data(
    session: Session,
    settings: Settings,
    payload: dict,
    *,
    dry_run: bool = False,
    read_file: Callable[[str], bytes | None] | None = None,
) -> dict:
    """Importa un'esportazione. Con `dry_run` esegue tutto e poi annulla le modifiche.

    `read_file` restituisce il contenuto di un'immagine dell'archivio ZIP, se c'è.
    """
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
    phone = payload.get("origin") == "phone"
    photo_jobs: list[tuple[str, int, int | None, str | None, dict, str | None]] = []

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
    matcher = _Matcher(session, list(entity_by_uid.values())) if phone else None
    records = list(enumerate(payload.get("entities", [])))
    if phone:
        records.sort(key=lambda pair: isinstance(pair[1], dict) and pair[1].get("kind") == "artwork")

    for index, record in records:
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
            if entity is None and matcher is not None and not record.get("untitled"):
                entity = matcher.find(
                    kind.name,
                    values.get("name"),
                    artist_id=id_by_uid.get(values.get("artist_id")),
                    city=values.get("city"),
                )
                if entity is not None:
                    entity_by_uid[uid] = entity
                    id_by_uid[uid] = entity.id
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
                if matcher is not None:
                    entity.name = coerced.get("name", "")
                    if not record.get("untitled"):
                        matcher.add(entity, id_by_uid.get(values.get("artist_id")))
            else:
                detail = load_details(session, [entity]).get(entity.id)
                if detail is None and kind.name in DETAIL_MODELS:
                    detail = DETAIL_MODELS[kind.name](entity_id=entity.id)
                    session.add(detail)
                if phone:
                    # dal telefono si completano i campi vuoti; una scheda nata sul telefono
                    # (stesso `uid`) accetta anche le correzioni fatte dopo l'ultima del PC
                    current = field_values(entity, detail)
                    born_there = record.get("origin") == "phone"
                    corrected = born_there and entity.uid == uid and _is_newer(
                        record.get("updated_at"), entity.updated_at
                    )
                    coerced = {
                        k: v
                        for k, v in coerced.items()
                        if born_there and v and v != current.get(k)
                        and (corrected or current.get(k) in (None, ""))
                    }
                    refs = {
                        k: v
                        for k, v in refs.items()
                        if born_there and v
                        and (current.get(k) is None or (corrected and id_by_uid.get(v) != current.get(k)))
                    }
                    if coerced or refs:
                        bump("updated", "entities")
                else:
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

    # --- dati personali, fonti e appunti delle entità ---
    for entity, index, record, created in imported_entities:
        uid = entity.uid
        try:
            if isinstance(record.get("tags"), list):
                set_tags(session, entity, [str(t) for t in record["tags"]], commit=False)
            personal = record.get("personal")
            if phone and not created and isinstance(personal, dict):
                current_entry = session.get(UserEntry, entity.id)
                if current_entry is not None:
                    personal = _phone_personal(
                        current_entry, personal, seen_before=record.get("origin") == "pc"
                    )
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
                present_notes: set[str] = set()
                if phone:
                    present_notes = set(session.scalars(select(Note.body).where(Note.entity_id == entity.id)))
                elif not created:
                    session.execute(delete(Note).where(Note.entity_id == entity.id))
                for note in record["notes"]:
                    body = (note.get("body") or "").strip() if isinstance(note, dict) else ""
                    if body and body not in present_notes:
                        session.add(Note(entity_id=entity.id, body=body))
                        if phone:
                            present_notes.add(body)
                            bump("created", "notes")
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
                if isinstance(photo, dict):
                    photo_jobs.append(("entities", index, entity.id, photo.get("visit_uid"), photo, uid))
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
            city = (record.get("city") or "").strip()[:120] or None
            if museum_id is None and matcher is not None:
                museum = matcher.find("museum", name, city=city)
                museum_id = museum.id if museum else None
            if museum_id is not None:
                name = session.get(Entity, museum_id).name
            if not name:
                raise ApiError(422, "missing_museum_name", "Visita senza museo.")
            visit = session.scalar(select(Visit).where(Visit.uid == record["uid"]))
            created = visit is None
            # appunti e dati (museo, città, data) si cambiano in momenti diversi
            newer = not created and _is_newer(record.get("updated_at"), visit.updated_at)
            data_newer = not created and _is_newer(record.get("data_updated_at"), visit.updated_at)
            fields = {
                "visit_date": visit_date,
                "museum_name": name[:255],
                "museum_id": museum_id,
                "place_id": place_id,
                "city": city,
                "notes": (record.get("notes") or "").strip() or None,
            }
            if created:
                visit = Visit(uid=record["uid"], **fields)
                session.add(visit)
                session.flush()
                bump("created", "visits")
            else:
                for key, value in fields.items():
                    current = getattr(visit, key)
                    if not phone:
                        setattr(visit, key, value)
                    elif key == "notes":
                        if newer or not current:
                            visit.notes = _merge_text(current, value)
                    elif value and (data_newer or not current):
                        # dal telefono non si svuota mai un campo dell'archivio
                        setattr(visit, key, value)
                bump("updated", "visits")
            present = {
                item.entity_id: item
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
                    if phone and (newer or not present[entity_id].note):
                        present[entity_id].note = _merge_text(present[entity_id].note, item.get("note"))
                    bump("skipped", "visit_items")
                    continue
                position += 1
                added = VisitItem(
                    visit_id=visit.id,
                    entity_id=entity_id,
                    note=(item.get("note") or "").strip() or None,
                    position=position,
                )
                session.add(added)
                present[entity_id] = added
                bump("created", "visit_items")
            if isinstance(record.get("entries"), list):
                present_entries: set[str] = set()
                if phone:
                    present_entries = set(session.scalars(select(Note.body).where(Note.visit_id == visit.id)))
                elif not created:
                    session.execute(delete(Note).where(Note.visit_id == visit.id))
                for note in record["entries"]:
                    body = (note.get("body") or "").strip() if isinstance(note, dict) else ""
                    if body and body not in present_entries:
                        session.add(Note(visit_id=visit.id, body=body))
            for photo in record.get("photos") or []:
                if isinstance(photo, dict):
                    photo_jobs.append(("visits", index, None, record["uid"], photo, record["uid"]))
        except ApiError as exc:
            error("visits", index, exc.message)
        except (TypeError, ValueError, AttributeError) as exc:
            error("visits", index, f"Record non valido: {exc}")

    # --- immagini (per ultime: possono appartenere a una visita appena creata) ---
    session.flush()
    visit_ids = dict(session.execute(select(Visit.uid, Visit.id)).all())
    photo_uids = set(session.scalars(select(Photo.uid)))
    for section, index, entity_id, visit_uid, photo, owner_uid in photo_jobs:
        uid = photo.get("uid")
        if uid in photo_uids:
            continue
        data = None
        if read_file is not None and photo.get("file"):
            data = read_file(str(photo["file"]))
        if data is None:
            duplicate = session.scalar(select(Photo).where(Photo.sha256 == photo.get("sha256")))
            if duplicate is not None and photo_path(settings, duplicate, "thumb").exists():
                continue
            warn(
                section,
                f"Immagine non presente nell'archivio: {photo.get('original_filename') or uid}. "
                "Per ripristinare le foto usa un backup completo.",
                owner_uid,
            )
            continue
        visit_id = visit_ids.get(visit_uid) if visit_uid else None
        if entity_id is None and visit_id is None:
            warn(section, "Immagine senza opera né visita: saltata.", owner_uid)
            continue
        same_owner = Photo.entity_id == entity_id if entity_id is not None else Photo.visit_id == visit_id
        digest = hashlib.sha256(data).hexdigest()
        if session.scalar(select(Photo.id).where(Photo.sha256 == digest, same_owner)):
            bump("skipped", "photos")
            continue
        if not dry_run:
            try:
                with session.begin_nested():
                    save_photo(
                        session,
                        settings,
                        io.BytesIO(data),
                        photo.get("original_filename"),
                        entity_id=entity_id,
                        visit_id=visit_id,
                        caption=(photo.get("caption") or "").strip() or None,
                        uid=uid if isinstance(uid, str) and UID_PATTERN.fullmatch(uid) else None,
                        taken_at=_instant(photo.get("taken_at")),
                        commit=False,
                    )
            except ApiError as exc:
                error(section, index, exc.message)
                continue
        photo_uids.add(uid)
        bump("created", "photos")

    if dry_run:
        session.rollback()
    else:
        session.commit()
    return report
