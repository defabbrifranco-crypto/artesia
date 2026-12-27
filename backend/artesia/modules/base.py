"""Interfacce dei moduli che verranno integrati nelle fasi successive.

Nessuno di questi moduli è attivo: il registro è vuoto e lo stato di ciascuno è
dichiarato nell'API (`/api/modules`) e nella pagina Impostazioni. Le interfacce
servono a fissare i contratti, non a simulare funzionalità.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True)
class ModuleStatus:
    name: str
    label: str
    available: bool
    phase: int
    description: str
    reason: str
    required_for: tuple[str, ...] = ()


@dataclass
class OcrResult:
    text: str
    language: str
    confidence: float | None = None
    lines: list[str] = field(default_factory=list)


@dataclass
class LabelFields:
    """Campi ricavati da una targhetta. `recognized` contiene solo ciò che è stato letto."""

    recognized: dict[str, str] = field(default_factory=dict)
    raw_text: str = ""


@dataclass
class ImageFingerprint:
    digest: str
    algorithm: str


@dataclass
class RecognitionCandidate:
    entity_id: int | None
    title: str
    artist: str | None
    confidence: float
    source: str
    evidence: str


@dataclass
class CatalogRecord:
    source: str
    catalog_id: str
    title: str
    artist: str | None = None
    date: str | None = None
    technique: str | None = None
    location: str | None = None
    url: str | None = None
    image_url: str | None = None
    license: str | None = None
    accessed_at: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class AssistantAnswer:
    text: str
    citations: list[dict[str, Any]] = field(default_factory=list)
    provider: str = ""
    model: str = ""


@runtime_checkable
class OcrEngine(Protocol):
    name: str

    def recognize(self, image_path: Path) -> OcrResult: ...


@runtime_checkable
class LabelParser(Protocol):
    def parse(self, result: OcrResult) -> LabelFields: ...


@runtime_checkable
class ImageMatcher(Protocol):
    name: str

    def fingerprint(self, image_path: Path) -> ImageFingerprint: ...

    def similarity(self, a: ImageFingerprint, b: ImageFingerprint) -> float: ...


@runtime_checkable
class Recognizer(Protocol):
    name: str

    def identify(self, image_path: Path, candidates: list[dict]) -> list[RecognitionCandidate]: ...


@runtime_checkable
class CatalogProvider(Protocol):
    name: str
    label: str

    def search(self, query: str, *, limit: int = 20) -> list[CatalogRecord]: ...

    def get(self, catalog_id: str) -> CatalogRecord | None: ...


@runtime_checkable
class AiProvider(Protocol):
    name: str
    model: str

    def answer(self, question: str, context: list[dict]) -> AssistantAnswer: ...


MODULE_TYPES = {
    "ocr": OcrEngine,
    "label_parser": LabelParser,
    "image_matcher": ImageMatcher,
    "recognizer": Recognizer,
    "catalog": CatalogProvider,
    "ai": AiProvider,
}

_registry: dict[str, dict[str, Any]] = {module_type: {} for module_type in MODULE_TYPES}


def register(module_type: str, implementation: Any) -> None:
    """Registra un'implementazione reale di un modulo."""
    if module_type not in MODULE_TYPES:
        raise ValueError(f"Tipo di modulo sconosciuto: {module_type}")
    expected = MODULE_TYPES[module_type]
    missing = [name for name in expected.__protocol_attrs__ if not hasattr(implementation, name)]
    if missing:
        raise TypeError(f"Il modulo «{module_type}» non espone: {', '.join(missing)}")
    name = getattr(implementation, "name", None) or type(implementation).__name__
    _registry[module_type][name] = implementation


def unregister(module_type: str, name: str) -> None:
    _registry.get(module_type, {}).pop(name, None)


def get(module_type: str, name: str | None = None) -> Any | None:
    """Restituisce un modulo registrato, oppure None se non è disponibile."""
    entries = _registry.get(module_type, {})
    if not entries:
        return None
    if name is None:
        return next(iter(entries.values()))
    return entries.get(name)


def available(module_type: str) -> list[str]:
    return sorted(_registry.get(module_type, {}))


_PLANNED = (
    ModuleStatus(
        "ocr",
        "OCR delle targhette",
        False,
        2,
        "Estrae il testo dalle fotografie delle targhette museali.",
        "Nessun motore OCR è collegato. Il motore OCR di Windows (lingua italiana) è "
        "presente sul PC ed è già stato provato: il collegamento è previsto nella Fase 2.",
        ("Riconoscimento delle didascalie",),
    ),
    ModuleStatus(
        "label_parser",
        "Lettura dei campi della targhetta",
        False,
        2,
        "Individua autore, titolo, datazione e tecnica nel testo letto.",
        "Nessun parser è collegato. I campi restano da confermare a mano.",
    ),
    ModuleStatus(
        "image_matcher",
        "Confronto con le immagini archiviate",
        False,
        2,
        "Trova immagini quasi identiche a quella fotografata.",
        "Nessun algoritmo di confronto è collegato. È previsto un hash percettivo, che "
        "riconosce la stessa opera in foto quasi identiche ma non opere simili.",
    ),
    ModuleStatus(
        "recognizer",
        "Riconoscimento automatico delle opere",
        False,
        2,
        "Propone identificazioni con un grado di affidabilità.",
        "Nessun modello di riconoscimento è collegato. Non esiste un modello adatto tra "
        "quelli installati: l'identificazione resta manuale.",
    ),
    ModuleStatus(
        "catalog",
        "Cataloghi esterni",
        False,
        2,
        "Cerca nei cataloghi pubblici (Europeana, Wikimedia Commons, Met, Rijksmuseum, "
        "British Museum, Getty, ICCD).",
        "Nessun catalogo è collegato. I dati si inseriscono a mano o si importano da file JSON.",
    ),
    ModuleStatus(
        "ai",
        "Assistente culturale",
        False,
        3,
        "Risponde alle domande usando l'archivio e citando le fonti.",
        "Nessun provider è collegato. LM Studio è installato con modelli locali: "
        "l'integrazione è prevista nella Fase 3.",
    ),
)


def statuses() -> list[dict]:
    """Stato di tutti i moduli: quelli pianificati e quelli effettivamente registrati."""
    result = [asdict(status) for status in _PLANNED]
    for module_type, entries in _registry.items():
        for name in entries:
            result.append(
                {
                    "name": f"{module_type}:{name}",
                    "label": f"{module_type} — {name}",
                    "available": True,
                    "phase": 0,
                    "description": "Modulo registrato.",
                    "reason": "",
                    "required_for": (),
                }
            )
    return result
