/* Lo stato dell'app: schede, visite ed elenco delle foto in memoria, scritti subito su IndexedDB. */
import { useSyncExternalStore } from "react";
import { db } from "./db";
import { prepare } from "./images";
import {
  emptyPersonal,
  nameKey,
  newUid,
  now,
  text,
  today,
  UNTITLED,
  type Card,
  type Personal,
  type Photo,
  type Visit,
} from "./model";

export interface State {
  ready: boolean;
  cards: Map<string, Card>;
  visits: Map<string, Visit>;
  photos: Map<string, Photo>;
}

let state: State = { ready: false, cards: new Map(), visits: new Map(), photos: new Map() };
const listeners = new Set<() => void>();

export const getState = () => state;

function emit(patch: Partial<State> = {}) {
  state = { ...state, ...patch };
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export const useStore = (): State => useSyncExternalStore(subscribe, getState);

/** Avvisa l'interfaccia se il telefono non riesce a salvare (di solito: memoria piena). */
export const failures = new EventTarget();
function failed(error: unknown) {
  console.error(error);
  failures.dispatchEvent(new Event("failure"));
}

export async function load() {
  const base = await db();
  const [cards, visits, photos] = await Promise.all([base.getAll("cards"), base.getAll("visits"), base.getAll("photos")]);
  emit({
    ready: true,
    cards: new Map(cards.map((c) => [c.uid, c])),
    visits: new Map(visits.map((v) => [v.uid, v])),
    photos: new Map(photos.map((p) => [p.uid, p])),
  });
}

export function putCard(card: Card): Promise<void> {
  emit({ cards: new Map(state.cards).set(card.uid, card) });
  return db().then((base) => base.put("cards", card)).then(() => {}, failed);
}

export function putVisit(visit: Visit): Promise<void> {
  emit({ visits: new Map(state.visits).set(visit.uid, visit) });
  return db().then((base) => base.put("visits", visit)).then(() => {}, failed);
}

export function putPhoto(photo: Photo): Promise<void> {
  emit({ photos: new Map(state.photos).set(photo.uid, photo) });
  return db().then((base) => base.put("photos", photo)).then(() => {}, failed);
}

/** Salva insieme la scheda della foto e le sue due immagini. */
export async function storePhoto(photo: Photo, large: Blob, thumb: Blob) {
  const base = await db();
  const tx = base.transaction(["photos", "large", "thumbs"], "readwrite");
  await Promise.all([
    tx.objectStore("large").put({ uid: photo.uid, blob: large }),
    tx.objectStore("thumbs").put({ uid: photo.uid, blob: thumb }),
    tx.objectStore("photos").put(photo),
    tx.done,
  ]);
  emit({ photos: new Map(state.photos).set(photo.uid, photo) });
}

/* ---------- foto ---------- */

export async function addPhoto(
  file: Blob & { name?: string; lastModified?: number },
  owner: { visit_uid?: string | null; entity_uid?: string | null },
): Promise<string> {
  const { large, thumb } = await prepare(file);
  const photo: Photo = {
    uid: newUid(),
    entity_uid: owner.entity_uid ?? null,
    visit_uid: owner.visit_uid ?? null,
    origin: "phone",
    taken_at: new Date(file.lastModified || Date.now()).toISOString(),
    created_at: now(),
    filename: file.name ?? null,
  };
  await storePhoto(photo, large, thumb);
  if (photo.visit_uid) touchVisit(photo.visit_uid);
  return photo.uid;
}

export async function removePhoto(uid: string) {
  const photos = new Map(state.photos);
  photos.delete(uid);
  emit({ photos });
  try {
    const base = await db();
    const tx = base.transaction(["photos", "large", "thumbs"], "readwrite");
    await Promise.all([
      tx.objectStore("photos").delete(uid),
      tx.objectStore("large").delete(uid),
      tx.objectStore("thumbs").delete(uid),
      tx.done,
    ]);
  } catch (error) {
    failed(error);
  }
}

const byOrder = (a: Photo, b: Photo) =>
  Number(b.primary ?? false) - Number(a.primary ?? false) || a.created_at.localeCompare(b.created_at);

export const photosOf = (s: State, match: (p: Photo) => boolean) => [...s.photos.values()].filter(match).sort(byOrder);

/** Per gli elenchi: la prima foto di ogni scheda, calcolata una volta sola. */
export function coversByCard(s: State): Map<string, Photo> {
  const covers = new Map<string, Photo>();
  for (const photo of [...s.photos.values()].sort(byOrder)) {
    if (photo.entity_uid && !covers.has(photo.entity_uid)) covers.set(photo.entity_uid, photo);
  }
  return covers;
}

export function visitCover(s: State, visit: Visit, covers = coversByCard(s)): Photo | undefined {
  return (
    photosOf(s, (p) => p.visit_uid === visit.uid)[0] ??
    visit.items.map((item) => covers.get(item.entity_uid)).find(Boolean)
  );
}

/* ---------- schede ---------- */

export function findCard(kind: string, name: string, accept: (c: Card) => boolean = () => true): Card | undefined {
  const key = nameKey(name);
  if (!key) return undefined;
  return [...state.cards.values()].find((c) => c.kind === kind && !c.untitled && nameKey(c.values.name) === key && accept(c));
}

export function createCard(kind: string, values: Record<string, unknown>, untitled = false): Card {
  const card: Card = {
    uid: newUid(),
    kind,
    origin: "phone",
    values,
    personal: emptyPersonal(),
    notes: [],
    ...(untitled ? { untitled: true } : {}),
    createdAt: now(),
  };
  void putCard(card);
  return card;
}

/** Trova la scheda con quel nome, altrimenti la crea. Un nome vuoto non crea nulla. */
export function ensureCard(kind: "artist" | "museum", name: string, city = ""): Card | undefined {
  const clean = name.trim();
  if (!clean) return undefined;
  // due musei con lo stesso nome in città diverse sono due musei
  const sameCity = (c: Card) => !city || !text(c.values.city) || nameKey(c.values.city) === nameKey(city);
  return (
    findCard(kind, clean, kind === "museum" ? sameCity : undefined) ??
    createCard(kind, { name: clean, ...(city ? { city } : {}) })
  );
}

export function setPersonal(uid: string, patch: Partial<Personal>) {
  const card = state.cards.get(uid);
  if (card) void putCard({ ...card, personal: { ...card.personal, ...patch, updated_at: now() }, personalChanged: true });
}

export function addNote(uid: string, body: string) {
  const card = state.cards.get(uid);
  if (card && body.trim()) {
    void putCard({ ...card, notes: [...card.notes, { body: body.trim(), created_at: now(), local: true }] });
  }
}

export function removeNote(uid: string, index: number) {
  const card = state.cards.get(uid);
  if (card) void putCard({ ...card, notes: card.notes.filter((_, i) => i !== index) });
}

/** Corregge i dati di una scheda nata sul telefono. */
export function editCard(
  uid: string,
  input: { name: string; artist?: string; date_label?: string; technique?: string; city?: string },
) {
  const card = state.cards.get(uid);
  if (!card) return;
  const values: Record<string, unknown> = { ...card.values };
  const set = (key: string, value: string | undefined) => {
    if (value === undefined) return;
    if (value.trim()) values[key] = value.trim();
    else delete values[key];
  };
  if (input.name.trim()) values.name = input.name.trim();
  set("date_label", input.date_label);
  set("technique", input.technique);
  set("city", input.city);
  if (input.artist !== undefined) {
    const artist = ensureCard("artist", input.artist);
    if (artist) values.artist_id = artist.uid;
    else delete values.artist_id;
  }
  const untitled = card.untitled && values.name === card.values.name;
  void putCard({ ...card, values, untitled: untitled || undefined, editedAt: now() });
  // il nome del museo è ripetuto in ogni visita
  if (card.kind === "museum") {
    for (const visit of state.visits.values()) {
      if (visit.museum_uid === uid) {
        editVisitData(visit.uid, { museum_name: text(values.name), city: visit.city, visit_date: visit.visit_date });
      }
    }
  }
}

/** Completa una scheda nata sul telefono con i dati del catalogo, senza toccare ciò che c'è già. */
export function documentCard(uid: string, found: Record<string, string>) {
  const card = state.cards.get(uid);
  if (!card || card.origin !== "phone") return;
  const added = Object.entries(found).filter(([key, value]) => value && !text(card.values[key]));
  if (added.length) void putCard({ ...card, values: { ...card.values, ...Object.fromEntries(added) }, editedAt: now() });
}

/** Perché una scheda non si può eliminare, o stringa vuota se si può. */
export function blockedRemoval(card: Card): string {
  const all = [...state.cards.values()];
  if (card.kind === "artist" && all.some((c) => c.values.artist_id === card.uid)) return "Ha ancora delle opere.";
  if (card.kind === "museum") {
    if (all.some((c) => c.values.museum_id === card.uid)) return "Ha ancora delle opere.";
    if ([...state.visits.values()].some((v) => v.museum_uid === card.uid)) return "Ha ancora delle visite.";
  }
  return "";
}

/** Toglie una scheda dal telefono, con le sue foto, e la leva dalle visite. */
export async function removeCard(uid: string) {
  for (const photo of photosOf(state, (p) => p.entity_uid === uid)) await removePhoto(photo.uid);
  for (const visit of state.visits.values()) removeFromVisit(visit.uid, uid);
  const cards = new Map(state.cards);
  cards.delete(uid);
  emit({ cards });
  await db().then((base) => base.delete("cards", uid)).catch(failed);
}

/* ---------- visite ---------- */

export function createVisit(input: { museum_name: string; city: string; visit_date: string }): Visit {
  const city = input.city.trim();
  const museum = ensureCard("museum", input.museum_name, city)!;
  const moment = now();
  const visit: Visit = {
    uid: newUid(),
    origin: "phone",
    museum_uid: museum.uid,
    museum_name: text(museum.values.name),
    city: city || text(museum.values.city) || null,
    visit_date: input.visit_date || today(),
    notes: null,
    items: [],
    updated_at: moment,
    data_updated_at: moment,
    touched_at: moment,
    changed: true,
    createdAt: moment,
  };
  void putVisit(visit);
  return visit;
}

function changeVisit(uid: string, patch: Partial<Visit>) {
  const visit = state.visits.get(uid);
  if (visit) void putVisit({ ...visit, ...patch, touched_at: now(), changed: true });
}

/** Foto o opere aggiunte: la visita è da mandare, ma appunti e dati non sono cambiati. */
const touchVisit = (uid: string) => changeVisit(uid, {});

export function editVisitData(uid: string, input: { museum_name: string; city: string | null; visit_date: string }) {
  const visit = state.visits.get(uid);
  if (!visit) return;
  const city = (input.city ?? "").trim();
  const name = input.museum_name.trim() || visit.museum_name;
  let museum = visit.museum_uid ? state.cards.get(visit.museum_uid) : undefined;
  if (!museum || nameKey(museum.values.name) !== nameKey(name)) museum = ensureCard("museum", name, city);
  const moment = now();
  changeVisit(uid, {
    museum_uid: museum?.uid ?? visit.museum_uid,
    museum_name: museum ? text(museum.values.name) : name,
    city: city || null,
    visit_date: input.visit_date || visit.visit_date,
    updated_at: moment,
    data_updated_at: moment,
  });
}

export function setVisitNotes(uid: string, notes: string) {
  const visit = state.visits.get(uid);
  if (visit && (visit.notes ?? "") !== notes) changeVisit(uid, { notes: notes || null, updated_at: now() });
}

export function removeFromVisit(visitUid: string, cardUid: string) {
  const visit = state.visits.get(visitUid);
  if (visit?.items.some((i) => i.entity_uid === cardUid)) {
    // il PC non cancella mai: non c'è niente di nuovo da mandargli
    void putVisit({ ...visit, items: visit.items.filter((i) => i.entity_uid !== cardUid) });
    for (const photo of photosOf(state, (p) => p.visit_uid === visitUid && p.entity_uid === cardUid)) {
      void putPhoto({ ...photo, visit_uid: null });
    }
  }
}

export async function removeVisit(uid: string) {
  for (const photo of photosOf(state, (p) => p.visit_uid === uid)) {
    // le foto delle opere restano nelle loro schede
    if (photo.entity_uid) await putPhoto({ ...photo, visit_uid: null });
    else await removePhoto(photo.uid);
  }
  const visits = new Map(state.visits);
  visits.delete(uid);
  emit({ visits });
  await db().then((base) => base.delete("visits", uid)).catch(failed);
}

/**
 * Aggiunge un'opera a una visita. Se titolo e autore corrispondono a un'opera già presente
 * usa quella scheda, altrimenti ne crea una. Le foto indicate passano alla scheda dell'opera.
 */
export async function addWork(
  visitUid: string,
  input: { title: string; artist: string; note: string; photoUids: string[]; existing?: string; rating?: number | null },
): Promise<string> {
  const visit = state.visits.get(visitUid);
  if (!visit) throw new Error("La visita non esiste più.");
  const title = input.title.trim();
  let work = input.existing ? state.cards.get(input.existing) : undefined;
  if (!work) {
    const artist = ensureCard("artist", input.artist);
    work = title
      ? findCard("artwork", title, (c) => (artist ? c.values.artist_id === artist.uid : !c.values.artist_id))
      : undefined;
    if (!work) {
      const time = new Date().toLocaleTimeString("it-IT", { hour: "2-digit", minute: "2-digit" });
      work = createCard(
        "artwork",
        {
          name: title || `${UNTITLED} (${time})`,
          ...(artist ? { artist_id: artist.uid } : {}),
          ...(visit.museum_uid ? { museum_id: visit.museum_uid } : {}),
        },
        !title,
      );
    }
  }
  const personal: Partial<Personal> = {};
  // come sul PC: resta la prima data in cui è stata vista
  if (!work.personal.seen_at) personal.seen_at = visit.visit_date;
  if (input.rating) personal.rating = input.rating;
  if (Object.keys(personal).length) setPersonal(work.uid, personal);
  for (const uid of input.photoUids) {
    const photo = state.photos.get(uid);
    if (photo) await putPhoto({ ...photo, entity_uid: work.uid, visit_uid: visitUid });
  }
  const current = state.visits.get(visitUid)!;
  const note = input.note.trim() || null;
  const present = current.items.find((i) => i.entity_uid === work.uid);
  const items = present
    ? current.items.map((i) => (i === present && note ? { ...i, note: [i.note, note].filter(Boolean).join("\n") } : i))
    : [...current.items, { entity_uid: work.uid, note }];
  changeVisit(visitUid, { items, ...(note ? { updated_at: now() } : {}) });
  return work.uid;
}

/** Salva l'appunto su un'opera dentro una visita. */
export function setItemNote(visitUid: string, cardUid: string, note: string) {
  const visit = state.visits.get(visitUid);
  const item = visit?.items.find((i) => i.entity_uid === cardUid);
  if (!visit || !item || (item.note ?? "") === note) return;
  changeVisit(visitUid, {
    items: visit.items.map((i) => (i === item ? { ...i, note: note || null } : i)),
    updated_at: now(),
  });
}
