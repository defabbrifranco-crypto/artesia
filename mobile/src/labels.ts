/* I nomi dei campi, come li chiama il programma sul PC (backend/artesia/kinds.py). */

export const KIND_LABELS: Record<string, string> = {
  artwork: "Opera",
  artist: "Artista",
  museum: "Museo",
  place: "Luogo",
  movement: "Movimento artistico",
  period: "Periodo storico",
  school: "Scuola regionale",
  technique: "Tecnica artistica",
  subject: "Soggetto iconografico",
  patron: "Committente",
  concept: "Corrente culturale",
};

/** Testi lunghi, nell'ordine in cui si leggono. */
export const LONG_FIELDS: [string, string][] = [
  ["summary", "Sintesi"],
  ["description", "Descrizione"],
  ["iconography", "Che cosa raffigura"],
  ["historical_context", "Contesto storico e culturale"],
  ["provenance", "Provenienza"],
  ["curiosities", "Curiosità"],
  ["interpretation", "Interpretazione e analisi critica"],
  ["stylistic_analysis", "Analisi stilistica"],
  ["bibliography", "Bibliografia e fonti"],
];

export const SHORT_FIELDS: [string, string][] = [
  ["title_original", "Titolo originale"],
  ["title_it", "Titolo italiano"],
  ["object_type", "Tipologia"],
  ["attribution", "Attribuzione"],
  ["technique", "Tecnica"],
  ["materials", "Materiali"],
  ["dimensions", "Dimensioni"],
  ["inventory_number", "Inventario"],
  ["birth_label", "Nascita"],
  ["birth_year", "Anno di nascita"],
  ["death_label", "Morte"],
  ["death_year", "Anno di morte"],
  ["nationality", "Nazionalità o scuola"],
  ["address", "Indirizzo"],
  ["region", "Regione"],
  ["country", "Stato"],
  ["website", "Sito web"],
  ["date_start", "Dall'anno"],
  ["date_end", "All'anno"],
];

export const REF_FIELDS: [string, string][] = [
  ["movement_id", "Corrente artistica"],
  ["period_id", "Periodo storico"],
  ["place_id", "Luogo"],
  ["birth_place_id", "Nato a"],
  ["death_place_id", "Morto a"],
];

export const ASSERTION_STATUS: Record<string, string> = {
  documented: "Documentato",
  attributed: "Attribuito",
  hypothesis: "Ipotesi",
  interpretation: "Interpretazione",
};
