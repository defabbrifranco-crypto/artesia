/* I dati sul telefono. Schede e visite hanno la stessa forma dell'esportazione del PC. */

export type Origin = "phone" | "pc";

export interface NoteItem {
  body: string;
  created_at: string;
  /** scritto sul telefono e non ancora tornato dal PC */
  local?: boolean;
}

export interface Personal {
  rating: number | null;
  favorite: boolean;
  seen_at: string | null;
  updated_at?: string;
}

export interface Card {
  uid: string;
  kind: string;
  origin: Origin;
  values: Record<string, unknown>;
  personal: Personal;
  notes: NoteItem[];
  /** opera salvata senza titolo: non va mai unita ad altre */
  untitled?: boolean;
  personalChanged?: boolean;
  /** ultima correzione dei dati fatta sul telefono */
  editedAt?: string;
  /** informazioni con fonte, arrivate dal PC */
  assertions?: Assertion[];
  createdAt: string;
}

export interface Assertion {
  field: string;
  value: string;
  status: string;
  source?: string;
}

export interface VisitItem {
  entity_uid: string;
  note: string | null;
}

export interface Visit {
  uid: string;
  origin: Origin;
  museum_uid: string | null;
  museum_name: string;
  city: string | null;
  visit_date: string;
  notes: string | null;
  items: VisitItem[];
  /** ultima modifica di appunti o dati: decide chi prevale fra telefono e PC */
  updated_at: string;
  /** ultima modifica di museo, città o data fatta sul telefono */
  data_updated_at?: string;
  /** ultima cosa fatta sul telefono in questa visita, foto e opere comprese */
  touched_at?: string;
  /** modificata sul telefono dopo l'ultimo archivio arrivato dal PC */
  changed?: boolean;
  /** appunti datati scritti sul PC */
  entries?: NoteItem[];
  createdAt: string;
}

export interface Photo {
  uid: string;
  entity_uid: string | null;
  visit_uid: string | null;
  origin: Origin;
  taken_at: string | null;
  created_at: string;
  filename: string | null;
  /** immagine principale scelta sul PC */
  primary?: boolean;
  caption?: string | null;
}

export const UNTITLED = "Senza titolo";

export const newUid = () =>
  Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
export const now = () => new Date().toISOString();

/** La data di oggi nel fuso del telefono (toISOString darebbe quella di Londra). */
export function today(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** Stessa regola del PC per riconoscere due nomi uguali: senza maiuscole né accenti. */
export function nameKey(text: unknown): string {
  return String(text ?? "")
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .toUpperCase()
    .trim()
    .replace(/\s+/g, " ");
}

export const text = (value: unknown): string => (typeof value === "string" ? value : value == null ? "" : String(value));
export const cardName = (card: Card | undefined) => text(card?.values.name) || UNTITLED;

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "";
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("it-IT", { day: "numeric", month: "long", year: "numeric" });
}

export const emptyPersonal = (): Personal => ({ rating: null, favorite: false, seen_at: null });

export const later = (a?: string, b?: string) => Date.parse(a ?? "") > Date.parse(b || "1970-01-01");

/** Unisce due versioni di un appunto senza perdere nulla (stessa regola del PC). */
export function mergeText(main: string | null | undefined, other: string | null | undefined): string | null {
  const a = (main ?? "").trim();
  const b = (other ?? "").trim();
  if (!a || !b) return a || b || null;
  if (a.includes(b)) return a;
  if (b.includes(a)) return b;
  return `${a}\n\n${b}`;
}
