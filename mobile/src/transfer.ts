/*
 * Scambio con il PC. Il formato è quello dell'esportazione di ARTESIA:
 * uno ZIP con «artesia-export.json» e le immagini in «photos/».
 */
import { Zip, ZipDeflate, ZipPassThrough, strToU8 } from "fflate";
import { db } from "./db";
import { thumbnail } from "./images";
import {
  emptyPersonal,
  later,
  mergeText,
  nameKey,
  now,
  text,
  type Assertion,
  type Card,
  type NoteItem,
  type Origin,
  type Personal,
  type Photo,
  type Visit,
} from "./model";
import { getState, photosOf, putCard, putPhoto, putVisit, removeCard, storePhoto } from "./store";
import { sound } from "./validate";
import { MAX_DATA, readZip, tooBig, type ZipEntries } from "./zip";

interface PhotoRecord {
  uid: string;
  file?: string;
  original_filename?: string | null;
  taken_at?: string | null;
  visit_uid?: string | null;
  is_primary?: boolean;
  caption?: string | null;
}
interface CardRecord {
  uid: string;
  kind: string;
  origin?: Origin;
  values: Record<string, unknown>;
  untitled?: boolean;
  personal?: Personal;
  notes?: NoteItem[];
  photos?: PhotoRecord[];
  updated_at?: string;
  assertions?: { field: string; value: string; status: string; source_uid?: string | null }[];
}
interface VisitRecord {
  uid: string;
  museum_uid?: string | null;
  museum_name: string;
  city?: string | null;
  visit_date: string;
  notes?: string | null;
  updated_at?: string;
  data_updated_at?: string;
  items?: { entity_uid: string; note?: string | null; position?: number }[];
  photos?: PhotoRecord[];
  entries?: NoteItem[];
}
interface Archive {
  app: string;
  format: string;
  format_version: number;
  origin?: Origin;
  sources?: { uid: string; title?: string | null }[];
  entities: CardRecord[];
  visits: VisitRecord[];
}

const REFERENCES = ["artist_id", "museum_id"];

/* ---------- telefono → PC ---------- */

/** Ciò che è stato creato o cambiato sul telefono, più le schede a cui fa riferimento. */
export function outgoing() {
  const state = getState();
  const photos = photosOf(state, (p) => p.origin === "phone");
  const wanted = new Set<string>();
  const changedCard = (c: Card) =>
    c.origin === "phone" || c.personalChanged || Boolean(c.editedAt) || c.notes.some((n) => n.local);
  for (const card of state.cards.values()) if (changedCard(card)) wanted.add(card.uid);
  for (const photo of photos) if (photo.entity_uid) wanted.add(photo.entity_uid);
  const visits = [...state.visits.values()].filter(
    (v) => v.changed || photos.some((p) => p.visit_uid === v.uid),
  );
  for (const visit of visits) {
    for (const item of visit.items) wanted.add(item.entity_uid);
    if (visit.museum_uid) wanted.add(visit.museum_uid);
  }
  // autore e museo delle opere da mandare (il ciclo vede anche le schede aggiunte qui)
  for (const uid of wanted) {
    for (const field of REFERENCES) {
      const target = text(state.cards.get(uid)?.values[field]);
      if (target && state.cards.has(target)) wanted.add(target);
    }
  }
  const cards = [...wanted].map((uid) => state.cards.get(uid)).filter((c): c is Card => Boolean(c));
  return { cards, visits, photos };
}

function archiveOf(cards: Card[], visits: Visit[], photos: Photo[]): Archive & Record<string, unknown> {
  const record = (p: Photo): PhotoRecord => ({
    uid: p.uid,
    file: `photos/${p.uid}.jpg`,
    original_filename: p.filename,
    taken_at: p.taken_at,
    visit_uid: p.visit_uid,
  });
  return {
    app: "ARTESIA",
    format: "artesia-export",
    format_version: 1,
    origin: "phone",
    exported_at: now(),
    sources: [],
    relations: [],
    collections: [],
    entities: cards.map((c) => ({
      uid: c.uid,
      kind: c.kind,
      origin: c.origin,
      values: c.values,
      untitled: c.untitled,
      updated_at: c.editedAt,
      personal: c.personalChanged ? c.personal : undefined,
      notes: c.notes.filter((n) => n.local).map(({ body, created_at }) => ({ body, created_at })),
      photos: photos.filter((p) => p.entity_uid === c.uid).map(record),
    })),
    visits: visits.map((v) => ({
      uid: v.uid,
      museum_uid: v.museum_uid,
      museum_name: v.museum_name,
      city: v.city,
      visit_date: v.visit_date,
      notes: v.notes,
      updated_at: v.updated_at,
      data_updated_at: v.data_updated_at,
      items: v.items.map((item, i) => ({ ...item, position: i + 1 })),
      photos: photos.filter((p) => p.visit_uid === v.uid && !p.entity_uid).map(record),
    })),
  };
}

/** Scrive lo ZIP a pezzi, una foto alla volta, per non riempire la memoria. */
export async function writeArchive(sink: (chunk: Uint8Array<ArrayBuffer>) => void) {
  const { cards, visits, photos } = outgoing();
  let failure: Error | null = null;
  const zip = new Zip((error, chunk) => {
    if (error) failure = error;
    else sink(chunk as Uint8Array<ArrayBuffer>);
  });
  const json = new ZipDeflate("artesia-export.json");
  zip.add(json);
  json.push(strToU8(JSON.stringify(archiveOf(cards, visits, photos))), true);
  const base = await db();
  for (const photo of photos) {
    const stored = await base.get("large", photo.uid);
    if (!stored) continue;
    const entry = new ZipPassThrough(`photos/${photo.uid}.jpg`);
    zip.add(entry);
    entry.push(new Uint8Array(await stored.blob.arrayBuffer()), true);
    if (failure) throw failure;
  }
  zip.end();
  if (failure) throw failure;
}

/* ---------- PC (o un altro telefono) → telefono ---------- */

export interface Loaded {
  cards: number;
  visits: number;
  photos: number;
  /** foto che non si leggono, lasciate fuori */
  unreadable: number;
}

const damaged = () => new Error("Il file è danneggiato: non ho caricato nulla. Rifai l'archivio e riprova.");

async function parse(file: Blob): Promise<{ archive: Archive; entries: ZipEntries }> {
  const head = new Uint8Array(await file.slice(0, 2).arrayBuffer());
  let entries: ZipEntries = new Map();
  let json: string;
  if (head[0] === 0x50 && head[1] === 0x4b) {
    entries = await readZip(file);
    const data = entries.get("artesia-export.json");
    if (!data) throw new Error("Questo ZIP non è un archivio di ARTESIA. Sul PC usa «Archivio per il telefono».");
    json = new TextDecoder().decode(await data());
  } else {
    if (file.size > MAX_DATA) throw tooBig();
    json = await file.text();
  }
  let archive: Archive;
  try {
    archive = JSON.parse(json.replace(/^\uFEFF/, "")) as Archive;
  } catch {
    throw new Error("Il file non è un archivio di ARTESIA.");
  }
  if (archive?.app !== "ARTESIA" || archive.format !== "artesia-export" || archive.format_version !== 1) {
    throw new Error("Il file non è un archivio di ARTESIA, o è di una versione più recente.");
  }
  if (!sound(archive)) throw damaged();
  return { archive, entries };
}

const filled = (values: Record<string, unknown>) =>
  Object.fromEntries(Object.entries(values).filter(([, v]) => v !== null && v !== undefined && v !== ""));

/** La scheda creata qui che corrisponde a una del PC con un altro identificativo. */
function twin(record: CardRecord): Card | undefined {
  if (record.untitled) return undefined;
  const key = nameKey(record.values.name);
  return [...getState().cards.values()].find(
    (c) =>
      c.origin === "phone" &&
      !c.untitled &&
      c.kind === record.kind &&
      nameKey(c.values.name) === key &&
      (record.kind !== "artwork" || (Boolean(c.values.artist_id) && c.values.artist_id === record.values.artist_id)),
  );
}

/** La scheda del telefono prende l'identificativo del PC, così non resta un doppione. */
async function adopt(card: Card, uid: string) {
  const photos = photosOf(getState(), (p) => p.entity_uid === card.uid);
  // da qui fa fede la scheda del PC: le correzioni fatte sul telefono non la sostituiscono
  await putCard({ ...card, uid, editedAt: undefined });
  for (const other of [...getState().cards.values()]) {
    const field = REFERENCES.find((f) => other.values[f] === card.uid);
    if (field) await putCard({ ...other, values: { ...other.values, [field]: uid } });
  }
  for (const visit of [...getState().visits.values()]) {
    if (visit.museum_uid === card.uid || visit.items.some((i) => i.entity_uid === card.uid)) {
      await putVisit({
        ...visit,
        museum_uid: visit.museum_uid === card.uid ? uid : visit.museum_uid,
        items: visit.items.map((i) => (i.entity_uid === card.uid ? { ...i, entity_uid: uid } : i)),
      });
    }
  }
  for (const photo of photos) await putPhoto({ ...photo, entity_uid: uid });
  // foto, opere e visite ormai puntano al nuovo identificativo: si può togliere la vecchia
  await removeCard(card.uid);
}

/** La stessa regola con cui il PC accetta voto, preferito e data (_phone_personal). */
function keptByPc(theirs: Personal, mine: Personal, knewIt: boolean): Personal {
  const newer = later(mine.updated_at, theirs.updated_at);
  return {
    rating: mine.rating !== null && (theirs.rating === null || newer) ? mine.rating : theirs.rating,
    favorite: theirs.favorite || (mine.favorite && newer),
    seen_at: mine.seen_at && (!theirs.seen_at || (newer && knewIt)) ? mine.seen_at : theirs.seen_at,
  };
}

const samePersonal = (a: Personal, b: Personal) =>
  a.rating === b.rating && a.favorite === b.favorite && a.seen_at === b.seen_at;

async function mergeCard(record: CardRecord, fromPhone: boolean, sources: Map<string, string>) {
  let local = getState().cards.get(record.uid);
  if (!local && !fromPhone) {
    const match = twin(record);
    if (match) {
      await adopt(match, record.uid);
      local = getState().cards.get(record.uid);
    }
  }
  const incoming: NoteItem[] = (record.notes ?? []).map((n) => ({
    body: n.body,
    created_at: n.created_at,
    ...(fromPhone ? { local: true } : {}),
  }));
  const assertions: Assertion[] | undefined = record.assertions?.map((a) => ({
    field: a.field,
    value: a.value,
    status: a.status,
    source: sources.get(a.source_uid ?? ""),
  }));
  if (!local) {
    await putCard({
      uid: record.uid,
      kind: record.kind,
      origin: fromPhone ? (record.origin ?? "phone") : "pc",
      values: record.values,
      personal: { ...emptyPersonal(), ...record.personal },
      notes: incoming,
      untitled: record.untitled,
      personalChanged: fromPhone && Boolean(record.personal),
      editedAt: fromPhone ? record.updated_at : undefined,
      assertions,
      createdAt: now(),
    });
    return;
  }
  // il PC fa fede sui dati, a meno che il telefono li abbia corretti dopo
  const keepEdit = !fromPhone && Boolean(local.editedAt) && later(local.editedAt, record.updated_at);
  let values: Record<string, unknown>;
  if (fromPhone || keepEdit) values = { ...record.values, ...filled(local.values) };
  else if (local.origin === "pc") values = record.values;
  else values = { ...local.values, ...filled(record.values) };

  let { personal, personalChanged } = local;
  if (record.personal) {
    const theirs = { ...emptyPersonal(), ...record.personal };
    if (!personalChanged || (fromPhone && later(theirs.updated_at, personal.updated_at))) {
      personal = theirs;
      personalChanged = fromPhone;
    } else if (!fromPhone) {
      // che cosa resterebbe sul PC se gli mandassi le mie modifiche: se è quello che ha già,
      // non c'è più niente da mandare
      const after = keptByPc(theirs, personal, local.origin === "pc");
      if (samePersonal(after, theirs)) {
        personal = theirs;
        personalChanged = false;
      } else personal = { ...after, updated_at: personal.updated_at };
    }
  }
  const bodies = new Set(incoming.map((n) => n.body.trim()));
  // restano gli appunti del PC e quelli scritti qui che il PC non ha ancora
  const notes = [...incoming, ...local.notes.filter((n) => n.local && !bodies.has(n.body.trim()))].sort((a, b) =>
    a.created_at.localeCompare(b.created_at),
  );
  await putCard({
    ...local,
    origin: fromPhone || keepEdit ? local.origin : "pc",
    values,
    personal,
    personalChanged,
    notes,
    untitled: fromPhone || keepEdit ? local.untitled : undefined,
    editedAt: fromPhone || keepEdit ? local.editedAt : undefined,
    assertions: assertions ?? local.assertions,
  });
}

async function mergeVisit(record: VisitRecord, fromPhone: boolean) {
  const local = getState().visits.get(record.uid);
  const incoming: Visit = {
    uid: record.uid,
    origin: fromPhone ? "phone" : "pc",
    museum_uid: record.museum_uid ?? null,
    museum_name: record.museum_name,
    city: record.city ?? null,
    visit_date: record.visit_date,
    notes: record.notes ?? null,
    items: (record.items ?? []).map((i) => ({ entity_uid: i.entity_uid, note: i.note ?? null })),
    updated_at: record.updated_at ?? now(),
    data_updated_at: fromPhone ? record.data_updated_at : undefined,
    changed: fromPhone,
    entries: record.entries,
    createdAt: local?.createdAt ?? now(),
  };
  if (!local) {
    await putVisit(incoming);
    return;
  }
  const mine = Boolean(local.changed);
  const notesNewer = mine && later(local.updated_at, incoming.updated_at);
  const dataNewer = mine && later(local.data_updated_at, incoming.updated_at);
  const data = dataNewer ? local : incoming;
  const combine = (theirs: string | null, own: string | null | undefined) =>
    notesNewer ? (own ?? theirs) : mine ? mergeText(theirs, own) : theirs;

  const own = new Map(local.items.map((i) => [i.entity_uid, i]));
  const theirs = new Set(incoming.items.map((i) => i.entity_uid));
  // opere che il PC non conosce: restano solo se aggiunte qui, non se sul PC sono state tolte
  const extra = mine ? local.items.filter((i) => !theirs.has(i.entity_uid)) : [];
  const items = incoming.items.map((i) => ({ ...i, note: combine(i.note, own.get(i.entity_uid)?.note) }));
  const notes = combine(incoming.notes, local.notes);

  const dataDiffers =
    dataNewer &&
    (local.visit_date !== incoming.visit_date ||
      nameKey(local.museum_name) !== nameKey(incoming.museum_name) ||
      (local.city ?? "") !== (incoming.city ?? ""));
  const notesDiffer =
    (notes ?? "") !== (incoming.notes ?? "") || items.some((i, n) => (i.note ?? "") !== (incoming.items[n].note ?? ""));
  const unsent = dataDiffers || notesDiffer || extra.length > 0;

  await putVisit({
    ...incoming,
    origin: fromPhone ? local.origin : "pc",
    museum_uid: data.museum_uid,
    museum_name: data.museum_name,
    city: data.city,
    visit_date: data.visit_date,
    notes,
    items: [...items, ...extra],
    updated_at: notesDiffer ? (notesNewer ? local.updated_at : now()) : incoming.updated_at,
    data_updated_at: dataDiffers ? local.data_updated_at : undefined,
    touched_at: local.touched_at,
    changed: fromPhone || unsent,
    entries: record.entries ?? local.entries,
  });
}

async function mergePhoto(
  record: PhotoRecord,
  owner: { entity_uid: string | null; visit_uid: string | null },
  entries: ZipEntries,
  fromPhone: boolean,
): Promise<"new" | "known" | "unreadable"> {
  const extra = { primary: record.is_primary || undefined, caption: record.caption ?? null };
  const known = getState().photos.get(record.uid);
  if (known) {
    // è arrivata dal PC: non va più rimandata
    if (!fromPhone) {
      await putPhoto({ ...known, ...extra, origin: "pc", entity_uid: owner.entity_uid ?? known.entity_uid });
    }
    return "known";
  }
  const read = record.file ? entries.get(record.file) : undefined;
  if (!read) return "known";
  let large: Blob;
  let thumb: Blob;
  try {
    large = new Blob([await read()], { type: "image/jpeg" });
    thumb = await thumbnail(large);
  } catch (error) {
    console.error(error);
    return "unreadable";
  }
  // fuori dal «try»: se manca lo spazio ci si deve fermare e dirlo
  await storePhoto(
    {
      uid: record.uid,
      ...owner,
      ...extra,
      origin: fromPhone ? "phone" : "pc",
      taken_at: record.taken_at ?? null,
      created_at: record.taken_at ?? now(),
      filename: record.original_filename ?? null,
    },
    large,
    thumb,
  );
  return "new";
}

export interface Opened {
  archive: Archive;
  entries: ZipEntries;
  cards: number;
  visits: number;
  photos: number;
}

/** Apre e controlla il file senza scrivere nulla. */
export async function openArchive(file: Blob): Promise<Opened> {
  const { archive, entries } = await parse(file);
  const owners = [...(archive.entities ?? []), ...(archive.visits ?? [])];
  return {
    archive,
    entries,
    cards: archive.entities?.length ?? 0,
    visits: archive.visits?.length ?? 0,
    photos: owners.reduce((sum, owner) => sum + (owner.photos?.length ?? 0), 0),
  };
}

export async function loadArchive({ archive, entries }: Opened, progress: (message: string) => void): Promise<Loaded> {
  const fromPhone = archive.origin === "phone";
  const records = [...(archive.entities ?? [])].sort((a, b) => Number(a.kind === "artwork") - Number(b.kind === "artwork"));
  const done: Loaded = { cards: 0, visits: 0, photos: 0, unreadable: 0 };
  const sources = new Map((archive.sources ?? []).map((s) => [s.uid, text(s.title)]));

  progress("Carico le schede…");
  for (const record of records) {
    await mergeCard(record, fromPhone, sources);
    done.cards++;
  }
  for (const record of archive.visits ?? []) {
    await mergeVisit(record, fromPhone);
    done.visits++;
  }
  const jobs = [
    ...records.flatMap((c) => (c.photos ?? []).map((p) => ({ p, entity: c.uid, visit: p.visit_uid ?? null }))),
    ...(archive.visits ?? []).flatMap((v) => (v.photos ?? []).map((p) => ({ p, entity: null, visit: v.uid }))),
  ];
  for (const [i, job] of jobs.entries()) {
    progress(`Carico le foto: ${i + 1} di ${jobs.length}`);
    const result = await mergePhoto(job.p, { entity_uid: job.entity, visit_uid: job.visit }, entries, fromPhone);
    if (result === "new") done.photos++;
    else if (result === "unreadable") done.unreadable++;
  }
  return done;
}

/** C'è qualcosa di più recente dell'ultimo invio al PC? */
export function hasNews(since: string): boolean {
  const state = getState();
  const after = (moment?: string) => Boolean(moment) && later(moment, since);
  return (
    [...state.photos.values()].some((p) => p.origin === "phone" && after(p.created_at)) ||
    [...state.visits.values()].some((v) => v.changed && after(v.touched_at ?? v.updated_at)) ||
    [...state.cards.values()].some(
      (c) =>
        (c.origin === "phone" && after(c.createdAt)) ||
        after(c.editedAt) ||
        (c.personalChanged && after(c.personal.updated_at)) ||
        c.notes.some((n) => n.local && after(n.created_at)),
    )
  );
}
