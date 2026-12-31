/*
 * Controllo di un archivio prima di scrivere qualsiasi cosa nel telefono. Un file fatto da ARTESIA
 * passa sempre; se qualcosa non ha la forma attesa il file è danneggiato o modificato, e non si
 * tocca nulla: meglio rifarlo che ritrovarsi con dati a metà o una pagina che non si apre.
 */

type Check = (value: unknown) => boolean;

const text: Check = (v) => typeof v === "string";
const day: Check = (v) => typeof v === "string" && /^\d{4}-\d{2}-\d{2}/.test(v);
/** come sul PC: 32 caratteri esadecimali */
const uid: Check = (v) => typeof v === "string" && /^[0-9a-f]{32}$/.test(v);
const number: Check = (v) => typeof v === "number";
const flag: Check = (v) => typeof v === "boolean" || typeof v === "number";
const plain: Check = (v) => v === null || ["string", "number", "boolean"].includes(typeof v);
/** un valore di un campo: semplice, o un elenco di valori semplici */
const value: Check = (v) => plain(v) || (Array.isArray(v) && v.every(plain));
const object: Check = (v) => typeof v === "object" && v !== null && !Array.isArray(v);

const optional = (check: Check): Check => (v) => v === undefined || v === null || check(v);
const list = (check: Check): Check => (v) => Array.isArray(v) && v.every(check);
const shape = (fields: Record<string, Check>): Check => (v) =>
  object(v) && Object.entries(fields).every(([key, check]) => check((v as Record<string, unknown>)[key]));
/** nessun identificativo ripetuto */
const distinct = (records: unknown[]) => new Set(records.map((r) => (r as { uid: string }).uid)).size === records.length;

const note = shape({ body: text, created_at: text });
const photo = shape({
  uid,
  file: optional(text),
  original_filename: optional(text),
  taken_at: optional(text),
  visit_uid: optional(uid),
  is_primary: optional(flag),
  caption: optional(text),
});
const card = shape({
  uid,
  kind: text,
  origin: optional(text),
  values: (v) => object(v) && Object.values(v as object).every(value),
  untitled: optional(flag),
  personal: optional(shape({ rating: optional(number), favorite: optional(flag), seen_at: optional(text), updated_at: optional(text) })),
  notes: optional(list(note)),
  photos: optional(list(photo)),
  updated_at: optional(text),
  assertions: optional(list(shape({ field: text, value, status: optional(text), source_uid: optional(text) }))),
});
const visit = shape({
  uid,
  museum_uid: optional(uid),
  museum_name: text,
  city: optional(text),
  visit_date: day,
  notes: optional(text),
  updated_at: optional(text),
  data_updated_at: optional(text),
  items: optional(list(shape({ entity_uid: uid, note: optional(text) }))),
  photos: optional(list(photo)),
  entries: optional(list(note)),
});
const archive = shape({
  entities: optional(list(card)),
  visits: optional(list(visit)),
  sources: optional(list(shape({ uid: text, title: optional(text) }))),
});

export function sound(data: unknown): boolean {
  if (!archive(data)) return false;
  const { entities, visits } = data as { entities?: unknown[] | null; visits?: unknown[] | null };
  return distinct(entities ?? []) && distinct(visits ?? []);
}
