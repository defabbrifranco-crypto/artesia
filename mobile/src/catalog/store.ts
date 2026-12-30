/*
 * Lo stato dei cataloghi: quali musei sono pronti, quale vale per ogni museo dell'app e lo
 * scaricamento in corso. Lo scaricamento continua mentre si usa l'app e, se si interrompe,
 * riparte da dove era arrivato.
 */
import { useSyncExternalStore } from "react";
import { formatDate } from "../model";
import { extractPoints, toGrayImage } from "../recognize/engine";
import { FEATURES_VERSION } from "../recognize/features";
import { catalogDb, type Museum, type Work } from "./db";
import { Busy, imageInfo, listWorks, Offline, onPause, requestImage, type ImageInfo } from "./wikimedia";

export interface Job {
  qid: string;
  phase: "list" | "images";
  done: number;
  total: number;
  /** secondi di attesa chiesti da Wikimedia; sparisce appena si va avanti */
  waiting?: number;
}

export interface Catalogs {
  ready: boolean;
  museums: Map<string, Museum>;
  /** scheda museo dell'app → codice Wikidata */
  links: Map<string, string>;
  job: Job | null;
  /** perché l'ultimo scaricamento si è fermato, per museo */
  stopped: Map<string, string>;
}

let state: Catalogs = { ready: false, museums: new Map(), links: new Map(), job: null, stopped: new Map() };
const listeners = new Set<() => void>();

export const getCatalogs = () => state;

function emit(patch: Partial<Catalogs>) {
  state = { ...state, ...patch };
  listeners.forEach((listener) => listener());
}

let loading: Promise<void> | undefined;

export function loadCatalogs(): Promise<void> {
  loading ??= (async () => {
    const base = await catalogDb();
    const [museums, links] = await Promise.all([base.getAll("museums"), base.getAll("links")]);
    emit({
      ready: true,
      museums: new Map(museums.map((m) => [m.qid, m])),
      links: new Map(links.map((l) => [l.card, l.qid])),
    });
  })();
  return loading;
}

export function useCatalogs(): Catalogs {
  void loadCatalogs().catch(console.error);
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    getCatalogs,
  );
}

export const catalogOf = (s: Catalogs, card: string | null | undefined): Museum | undefined =>
  s.museums.get(s.links.get(card ?? "") ?? "");

/** Scaricato tutto il possibile. Le immagini saltate si riprovano aggiornando l'elenco. */
export const isComplete = (m: Museum) => m.ready > 0 && m.ready + m.skipped >= m.total;

async function putMuseum(museum: Museum) {
  emit({ museums: new Map(state.museums).set(museum.qid, museum) });
  await (await catalogDb()).put("museums", museum);
}

async function link(card: string, qid: string) {
  emit({ links: new Map(state.links).set(card, qid) });
  await (await catalogDb()).put("links", { card, qid });
}

/** Cancella il catalogo di un museo e libera lo spazio. */
export async function removeCatalog(qid: string) {
  if (state.job?.qid === qid) await stopDownload();
  const base = await catalogDb();
  const tx = base.transaction(["museums", "works", "points", "thumbs", "links"], "readwrite");
  for (const name of ["works", "points", "thumbs"] as const) {
    const store = tx.objectStore(name);
    for (const key of await store.index("museum").getAllKeys(qid)) await store.delete(key);
  }
  await tx.objectStore("museums").delete(qid);
  const cards = [...state.links].filter(([, id]) => id === qid).map(([card]) => card);
  for (const card of cards) await tx.objectStore("links").delete(card);
  await tx.done;
  const museums = new Map(state.museums);
  museums.delete(qid);
  emit({ museums, links: new Map([...state.links].filter(([, id]) => id !== qid)) });
}

/** La scheda museo non c'è più: via il collegamento e, se era l'unico, anche il catalogo. */
export async function forgetCard(card: string) {
  await loadCatalogs();
  if (!state.links.has(card)) return;
  const links = new Map(state.links);
  links.delete(card);
  emit({ links });
  await (await catalogDb()).delete("links", card);
  await dropUnused();
}

/* ---------- scaricamento ---------- */

let running: { controller: AbortController; finished: Promise<void> } | null = null;

export async function stopDownload() {
  running?.controller.abort();
  await running?.finished;
}

/** Esegue `job` su tutti gli elementi, pochi per volta. Al primo errore non ne inizia altri. */
async function few<T>(items: T[], size: number, job: (item: T) => Promise<void>) {
  let next = 0;
  let failure: unknown;
  await Promise.all(
    Array.from({ length: size }, async () => {
      while (next < items.length && failure === undefined) {
        await job(items[next++]).catch((error) => {
          failure ??= error;
        });
      }
    }),
  );
  if (failure !== undefined) throw failure;
}

/** I cataloghi che nessun museo dell'app usa più occupano solo spazio. */
async function dropUnused() {
  const used = new Set(state.links.values());
  for (const qid of [...state.museums.keys()]) if (!used.has(qid)) await removeCatalog(qid);
}

async function download(qid: string, label: string, relist: boolean, signal: AbortSignal) {
  const base = await catalogDb();
  let works = await base.getAllFromIndex("works", "museum", qid);
  const museum: Museum = state.museums.get(qid) ?? { qid, label, total: 0, ready: 0, skipped: 0, engine: FEATURES_VERSION, updatedAt: "" };

  if (museum.engine !== FEATURES_VERSION) {
    works = works.map((w) => ({ ...w, state: "todo" }));
    museum.engine = FEATURES_VERSION;
  }
  if (relist || !works.length) {
    const listed = await listWorks(qid, signal);
    if (!listed.length) throw new Error("Su Wikidata non risultano opere con immagine per questo museo.");
    const known = new Map(works.map((w) => [w.qid, w]));
    const fresh: Work[] = listed.map((w) => {
      const old = known.get(w.qid);
      const same = old?.file === w.file && old.state === "done";
      return { ...old, ...w, key: `${qid}/${w.qid}`, museum: qid, state: same ? "done" : "todo" };
    });
    const tx = base.transaction(["works", "points", "thumbs"], "readwrite");
    // le opere che non sono più in elenco si tolgono
    for (const work of works) {
      if (!fresh.some((w) => w.key === work.key)) {
        await Promise.all([tx.objectStore("works").delete(work.key), tx.objectStore("points").delete(work.key), tx.objectStore("thumbs").delete(work.key)]);
      }
    }
    for (const work of fresh) await tx.objectStore("works").put(work);
    await tx.done;
    works = fresh;
  }
  // solo ora che il nuovo elenco c'è si butta un eventuale catalogo scelto per sbaglio
  await dropUnused();

  const pending = works.filter((w) => w.state !== "done");
  let done = works.length - pending.length;
  let processed = done;
  let skipped = 0;
  let failedInARow = 0;
  const update = () => putMuseum({ ...museum, label, total: works.length, ready: done, skipped, updatedAt: new Date().toISOString() });
  await update();
  emit({ job: { qid, phase: "images", done: processed, total: works.length } });

  for (let start = 0; start < pending.length; start += 50) {
    const batch = pending.slice(start, start + 50);
    const images = await imageInfo(batch.map((w) => w.file), signal);
    const one = async (work: Work) => {
      if (signal.aborted) throw new DOMException("Interrotto", "AbortError");
      const image: ImageInfo | undefined = images.get(work.file);
      try {
        if (!image) throw new Error("immagine mancante");
        const blob = await (await requestImage(image.url, signal)).blob();
        // le miniature sono larghe 330 o 500 pixel: si ridimensionano solo quelle altissime
        const gray = await toGrayImage(blob, 800);
        const { width, height } = gray;
        const points = await extractPoints(gray);
        const tx = base.transaction(["works", "points", "thumbs"], "readwrite");
        await Promise.all([
          tx.objectStore("points").put({ key: work.key, museum: qid, width, height, ...points }),
          tx.objectStore("thumbs").put({ key: work.key, museum: qid, blob }),
          tx.objectStore("works").put({
            ...work,
            state: "done",
            page: image.page,
            license: image.license,
            credit: image.credit,
            consulted: new Date().toISOString().slice(0, 10),
          }),
          tx.done,
        ]);
        done++;
        failedInARow = 0;
      } catch (error) {
        // senza rete o a memoria piena ci si ferma; un'immagine guasta si salta
        const stop = error instanceof Offline || error instanceof Busy || (error instanceof DOMException && error.name === "QuotaExceededError");
        if (signal.aborted || stop) throw error;
        // se non ne arriva più nessuna il guasto è altrove: inutile insistere con le altre
        if (++failedInARow >= 10) throw new Error("Le immagini non si lasciano scaricare. Riprova più tardi.");
        console.warn("Immagine saltata", work.file, error);
        await base.put("works", { ...work, state: "failed" });
        skipped++;
      }
      processed++;
      emit({ job: { qid, phase: "images", done: processed, total: works.length } });
      if (processed % 20 === 0) await update();
    };
    try {
      // due per volta: è quanto Wikimedia chiede per scaricare molte immagini
      await few(batch, 2, one);
    } finally {
      await update();
    }
  }
}

/**
 * Scarica (o riprende a scaricare) il catalogo di un museo per la scheda `card`.
 * `relist` richiede di nuovo l'elenco, per avere le opere aggiunte nel frattempo.
 */
export async function startDownload(card: string, qid: string, label: string, relist = false) {
  await stopDownload();
  await loadCatalogs();
  await link(card, qid);
  const controller = new AbortController();
  const stopped = new Map(state.stopped);
  stopped.delete(qid);
  emit({ stopped, job: { qid, phase: "list", done: 0, total: 0 } });
  if (!state.museums.has(qid)) {
    await putMuseum({ qid, label, total: 0, ready: 0, skipped: 0, engine: FEATURES_VERSION, updatedAt: new Date().toISOString() });
  }
  window.ArtesiaAndroid?.keepAwake?.(true);
  onPause((seconds) => {
    if (state.job?.qid === qid) emit({ job: { ...state.job, waiting: seconds } });
  });

  const finished = download(qid, label, relist, controller.signal)
    .catch((error) => {
      if (controller.signal.aborted) return;
      console.error(error);
      const full = error instanceof DOMException && error.name === "QuotaExceededError";
      const message = full ? "Memoria del telefono piena: libera spazio e riprendi." : error instanceof Error ? error.message : "Qualcosa è andato storto.";
      emit({ stopped: new Map(state.stopped).set(qid, message) });
    })
    .finally(() => {
      window.ArtesiaAndroid?.keepAwake?.(false);
      onPause(null);
      running = null;
      emit({ job: null });
    });
  running = { controller, finished };
}

/** Da dove vengono i dati di un'opera riconosciuta: finisce in «Bibliografia e fonti». */
export function sourceText(work: Pick<Work, "qid" | "page" | "license" | "credit" | "consulted">): string {
  const terms = [work.license, work.credit].filter(Boolean).join(", ");
  return [
    `Opera riconosciuta da una foto e confermata a mano. Dati da Wikidata${work.consulted ? `, consultato il ${formatDate(work.consulted)}` : ""}: https://www.wikidata.org/wiki/${work.qid}`,
    work.page ? `Immagine di confronto da Wikimedia Commons: ${work.page}${terms ? ` (${terms})` : ""}` : "",
  ]
    .filter(Boolean)
    .join("\n");
}
