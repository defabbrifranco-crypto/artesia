"""Registro dei tipi di entità, dei campi e delle relazioni.

Aggiungere un tipo di entità o un tipo di relazione significa aggiungere una voce
qui: i moduli di validazione, le API e i moduli dell'interfaccia leggono questo
registro. I tipi con una tabella propria (opera, artista, museo, luogo) richiedono
anche una migrazione; tutti gli altri usano i campi comuni e `entities.extra`.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .errors import ApiError


@dataclass(frozen=True)
class FieldDef:
    name: str
    label: str
    type: str  # text | longtext | year | number | bool | ref | select | url
    section: str = "identity"  # identity | context | documented | interpretation
    required: bool = False
    ref_kind: str | None = None
    options: tuple[str, ...] = ()
    placeholder: str = ""


@dataclass(frozen=True)
class KindDef:
    name: str
    label: str
    label_plural: str
    description: str
    name_label: str = "Nome"
    fields: tuple[FieldDef, ...] = ()
    hidden_common: tuple[str, ...] = ()  # campi comuni non mostrati per questo tipo
    has_detail_table: bool = False


@dataclass(frozen=True)
class RelationTypeDef:
    name: str
    label: str  # dal punto di vista dell'entità di partenza
    inverse_label: str  # dal punto di vista dell'entità di arrivo
    inverse: str | None = None  # None = simmetrica
    source_kinds: tuple[str, ...] | None = None
    target_kinds: tuple[str, ...] | None = None

    @property
    def symmetric(self) -> bool:
        return self.inverse is None


SECTIONS = {
    "identity": "Identità",
    "context": "Contesto e rapporti",
    "documented": "Documentazione",
    "interpretation": "Analisi e interpretazione",
}

COMMON_FIELDS: tuple[FieldDef, ...] = (
    FieldDef("name", "Nome", "text", "identity", required=True),
    FieldDef("summary", "Sintesi", "text", "identity"),
    FieldDef("date_label", "Datazione (testo)", "text", "identity", placeholder="c. 1493"),
    FieldDef("date_start", "Anno inizio", "year", "identity"),
    FieldDef("date_end", "Anno fine", "year", "identity"),
    FieldDef("description", "Descrizione documentata", "longtext", "documented"),
    FieldDef("interpretation", "Interpretazione e analisi critica", "longtext", "interpretation"),
)

OBJECT_TYPES = (
    "dipinto",
    "affresco",
    "scultura",
    "architettura",
    "disegno",
    "incisione",
    "fotografia",
    "arazzo",
    "ceramica",
    "manoscritto",
    "installazione",
    "altro",
)

KINDS: dict[str, KindDef] = {
    "artwork": KindDef(
        "artwork",
        "Opera",
        "Opere",
        "Dipinti, sculture, architetture e altre opere.",
        name_label="Titolo",
        has_detail_table=True,
        fields=(
            FieldDef("title_original", "Titolo originale", "text", "identity"),
            FieldDef("title_it", "Titolo italiano", "text", "identity"),
            FieldDef("object_type", "Tipologia", "select", "identity", options=OBJECT_TYPES),
            FieldDef("inventory_number", "Numero d'inventario", "text", "identity"),
            FieldDef("artist_id", "Autore", "ref", "context", ref_kind="artist"),
            FieldDef(
                "attribution", "Attribuzione", "text", "context",
                placeholder="attribuito a, bottega di…",
            ),
            FieldDef("technique", "Tecnica", "text", "context", placeholder="olio su tela"),
            FieldDef("materials", "Materiali", "text", "context"),
            FieldDef("dimensions", "Dimensioni", "text", "context", placeholder="cm 88 × 71"),
            FieldDef("museum_id", "Museo o collezione", "ref", "context", ref_kind="museum"),
            FieldDef("place_id", "Luogo (se diverso dal museo)", "ref", "context", ref_kind="place"),
            FieldDef("movement_id", "Corrente artistica", "ref", "context", ref_kind="movement"),
            FieldDef("period_id", "Periodo storico", "ref", "context", ref_kind="period"),
            FieldDef("provenance", "Provenienza", "longtext", "documented"),
            FieldDef("iconography", "Descrizione iconografica", "longtext", "documented"),
            FieldDef("historical_context", "Contesto storico e culturale", "longtext", "documented"),
            FieldDef("curiosities", "Curiosità documentate", "longtext", "documented"),
            FieldDef("bibliography", "Bibliografia e fonti", "longtext", "documented"),
            FieldDef("stylistic_analysis", "Analisi stilistica", "longtext", "interpretation"),
        ),
    ),
    "artist": KindDef(
        "artist",
        "Artista",
        "Artisti",
        "Pittori, scultori, architetti e altri autori.",
        name_label="Nome",
        has_detail_table=True,
        hidden_common=("date_label", "date_start", "date_end"),
        fields=(
            FieldDef("sort_name", "Ordinamento (Cognome, Nome)", "text", "identity"),
            FieldDef("birth_label", "Nascita (testo)", "text", "identity", placeholder="c. 1431"),
            FieldDef("birth_year", "Anno di nascita", "year", "identity"),
            FieldDef("death_label", "Morte (testo)", "text", "identity"),
            FieldDef("death_year", "Anno di morte", "year", "identity"),
            FieldDef("nationality", "Nazionalità o scuola", "text", "identity"),
            FieldDef("birth_place_id", "Luogo di nascita", "ref", "context", ref_kind="place"),
            FieldDef("death_place_id", "Luogo di morte", "ref", "context", ref_kind="place"),
            FieldDef("movement_id", "Corrente artistica", "ref", "context", ref_kind="movement"),
            FieldDef("period_id", "Periodo storico", "ref", "context", ref_kind="period"),
        ),
    ),
    "museum": KindDef(
        "museum",
        "Museo",
        "Musei",
        "Musei, gallerie, collezioni pubbliche e siti monumentali.",
        name_label="Nome del museo",
        has_detail_table=True,
        fields=(
            FieldDef("city", "Città", "text", "identity"),
            FieldDef("region", "Regione", "text", "identity"),
            FieldDef("country", "Stato", "text", "identity"),
            FieldDef("address", "Indirizzo", "text", "identity"),
            FieldDef("website", "Sito web", "url", "identity"),
            FieldDef("place_id", "Luogo sulla mappa", "ref", "context", ref_kind="place"),
            FieldDef("wishlist", "Da visitare", "bool", "context"),
        ),
    ),
    "place": KindDef(
        "place",
        "Luogo",
        "Luoghi",
        "Città, regioni e siti geografici.",
        has_detail_table=True,
        fields=(
            FieldDef("latitude", "Latitudine", "number", "identity", placeholder="44.8015"),
            FieldDef("longitude", "Longitudine", "number", "identity", placeholder="10.3299"),
            FieldDef("region", "Regione", "text", "identity"),
            FieldDef("country", "Stato", "text", "identity"),
        ),
    ),
    "movement": KindDef(
        "movement",
        "Movimento artistico",
        "Movimenti artistici",
        "Correnti e movimenti, per esempio il Barocco o il Futurismo.",
    ),
    "period": KindDef(
        "period",
        "Periodo storico",
        "Periodi storici",
        "Periodi, per esempio il Rinascimento o la Controriforma.",
    ),
    "school": KindDef(
        "school",
        "Scuola regionale",
        "Scuole regionali",
        "Scuole e tradizioni locali, per esempio la scuola veneta o emiliana.",
    ),
    "technique": KindDef(
        "technique",
        "Tecnica artistica",
        "Tecniche artistiche",
        "Tecniche e materiali, per esempio l'affresco o la tempera.",
    ),
    "subject": KindDef(
        "subject",
        "Soggetto iconografico",
        "Soggetti iconografici",
        "Soggetti rappresentati, per esempio la Maddalena o il mito di Dafne.",
    ),
    "patron": KindDef(
        "patron",
        "Committente",
        "Committenti",
        "Mecenati, famiglie e istituzioni committenti.",
    ),
    "concept": KindDef(
        "concept",
        "Corrente culturale",
        "Correnti culturali",
        "Correnti filosofiche, religiose e culturali.",
    ),
}

RELATION_TYPES: dict[str, RelationTypeDef] = {
    "influenced": RelationTypeDef(
        "influenced", "ha influenzato", "influenzato da", inverse="influenced_by"
    ),
    "influenced_by": RelationTypeDef(
        "influenced_by", "influenzato da", "ha influenzato", inverse="influenced"
    ),
    "teacher_of": RelationTypeDef(
        "teacher_of", "maestro di", "allievo di", inverse="student_of",
        source_kinds=("artist",), target_kinds=("artist",),
    ),
    "student_of": RelationTypeDef(
        "student_of", "allievo di", "maestro di", inverse="teacher_of",
        source_kinds=("artist",), target_kinds=("artist",),
    ),
    "contemporary_of": RelationTypeDef(
        "contemporary_of", "contemporaneo di", "contemporaneo di",
        source_kinds=("artist",), target_kinds=("artist",),
    ),
    "created_by": RelationTypeDef(
        "created_by", "opera di", "autore di", inverse="creator_of",
        source_kinds=("artwork",), target_kinds=("artist",),
    ),
    "creator_of": RelationTypeDef(
        "creator_of", "autore di", "opera di", inverse="created_by",
        source_kinds=("artist",), target_kinds=("artwork",),
    ),
    "commissioned_by": RelationTypeDef(
        "commissioned_by", "commissionata da", "committente di", inverse="commissioner_of",
        source_kinds=("artwork",), target_kinds=("patron",),
    ),
    "commissioner_of": RelationTypeDef(
        "commissioner_of", "committente di", "commissionata da", inverse="commissioned_by",
        source_kinds=("patron",), target_kinds=("artwork",),
    ),
    "depicts": RelationTypeDef(
        "depicts", "raffigura", "raffigurato in", inverse="depicted_in",
        source_kinds=("artwork",), target_kinds=("subject",),
    ),
    "depicted_in": RelationTypeDef(
        "depicted_in", "raffigurato in", "raffigura", inverse="depicts",
        source_kinds=("subject",), target_kinds=("artwork",),
    ),
    "uses_technique": RelationTypeDef(
        "uses_technique", "eseguita con", "tecnica usata in", inverse="technique_used_by",
        source_kinds=("artwork",), target_kinds=("technique",),
    ),
    "technique_used_by": RelationTypeDef(
        "technique_used_by", "tecnica usata in", "eseguita con", inverse="uses_technique",
        source_kinds=("technique",), target_kinds=("artwork",),
    ),
    "belongs_to": RelationTypeDef(
        "belongs_to", "appartiene a", "comprende", inverse="includes"
    ),
    "includes": RelationTypeDef("includes", "comprende", "appartiene a", inverse="belongs_to"),
    "part_of": RelationTypeDef("part_of", "fa parte di", "comprende", inverse="has_part"),
    "has_part": RelationTypeDef("has_part", "comprende", "fa parte di", inverse="part_of"),
    "located_in": RelationTypeDef(
        "located_in", "si trova a", "ospita", inverse="hosts"
    ),
    "hosts": RelationTypeDef("hosts", "ospita", "si trova a", inverse="located_in"),
    "related_to": RelationTypeDef("related_to", "collegato a", "collegato a"),
}

ASSERTION_STATUSES = {
    "documented": "Documentato",
    "attributed": "Attribuito",
    "hypothesis": "Ipotesi",
    "interpretation": "Interpretazione",
}

RELIABILITY_LEVELS = {"high": "Alta", "medium": "Media", "low": "Bassa"}

SOURCE_TYPES = {
    "museum_catalog": "Catalogo museale",
    "database": "Banca dati",
    "book": "Libro",
    "article": "Articolo",
    "website": "Sito web",
    "archive": "Archivio",
    "other": "Altro",
}


def get_kind(name: str) -> KindDef:
    try:
        return KINDS[name]
    except KeyError:
        raise ApiError(422, "unknown_kind", f"Tipo di entità sconosciuto: {name}") from None


def kind_fields(kind: KindDef) -> tuple[FieldDef, ...]:
    """Campi comuni visibili per il tipo, seguiti dai campi specifici."""
    common = tuple(f for f in COMMON_FIELDS if f.name not in kind.hidden_common)
    return common + kind.fields


def get_relation_type(name: str) -> RelationTypeDef:
    try:
        return RELATION_TYPES[name]
    except KeyError:
        raise ApiError(422, "unknown_relation_type", f"Tipo di relazione sconosciuto: {name}") from None


def check_relation_kinds(definition: RelationTypeDef, source_kind: str, target_kind: str) -> None:
    if definition.source_kinds and source_kind not in definition.source_kinds:
        raise ApiError(
            422,
            "invalid_relation",
            f"La relazione «{definition.label}» non può partire da un'entità di tipo {source_kind}.",
        )
    if definition.target_kinds and target_kind not in definition.target_kinds:
        raise ApiError(
            422,
            "invalid_relation",
            f"La relazione «{definition.label}» non può arrivare a un'entità di tipo {target_kind}.",
        )


def registry_payload() -> dict:
    """Registro completo, per i moduli dell'interfaccia."""
    return {
        "sections": SECTIONS,
        "kinds": [
            {
                **{k: v for k, v in asdict(kind).items() if k != "fields"},
                "fields": [asdict(f) for f in kind_fields(kind)],
            }
            for kind in KINDS.values()
        ],
        "relation_types": [
            {**asdict(rel), "symmetric": rel.symmetric} for rel in RELATION_TYPES.values()
        ],
        "assertion_statuses": ASSERTION_STATUSES,
        "reliability_levels": RELIABILITY_LEVELS,
        "source_types": SOURCE_TYPES,
    }
