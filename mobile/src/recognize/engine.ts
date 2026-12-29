/*
 * La parte del riconoscimento che sta nella pagina: decodifica le immagini, parla con il worker
 * che fa i conti e mette in parole il risultato. La foto non lascia il telefono.
 */
import { catalogDb, type Work } from "../catalog/db";
import { toGray, type Features, type Gray } from "./features";
import { confidence, type Confidence, type Entry, type Match } from "./match";
import type { Request } from "./worker";
import EngineWorker from "./worker?worker&inline";

/** lato massimo della foto per il confronto */
const PHOTO_SIDE = 960;

type WithoutId<T> = T extends unknown ? Omit<T, "id"> : never;

interface Call {
  resolve(result: unknown): void;
  reject(error: Error): void;
  progress?: (done: number) => void;
}

let worker: Worker | undefined;
let lastId = 0;
const calls = new Map<number, Call>();
/** quale catalogo ha in memoria il worker */
let loaded = "";

function stop(error: Error) {
  worker?.terminate();
  worker = undefined;
  loaded = "";
  calls.forEach((call) => call.reject(error));
  calls.clear();
}

function ask<T>(body: WithoutId<Request>, transfer: Transferable[] = [], progress?: Call["progress"]): Promise<T> {
  if (!worker) {
    worker = new EngineWorker();
    worker.onmessage = ({ data }) => {
      const call = calls.get(data.id);
      if (!call) return;
      if (data.progress !== undefined) return call.progress?.(data.progress);
      calls.delete(data.id);
      if (data.error) call.reject(new Error(data.error));
      else call.resolve(data.result);
    };
    worker.onerror = () => stop(new Error("Il riconoscimento si è fermato. Riprova."));
  }
  const id = ++lastId;
  return new Promise<T>((resolve, reject) => {
    calls.set(id, { resolve: resolve as Call["resolve"], reject, progress });
    worker!.postMessage({ ...body, id }, transfer);
  });
}

/** L'immagine in grigio, ridotta se il lato lungo supera `side`. */
export async function toGrayImage(source: Blob, side: number): Promise<Gray> {
  const bitmap = await createImageBitmap(source);
  try {
    const scale = Math.min(1, side / Math.max(bitmap.width, bitmap.height));
    const width = Math.max(1, Math.round(bitmap.width * scale));
    const height = Math.max(1, Math.round(bitmap.height * scale));
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext("2d", { willReadFrequently: true });
    if (!context) throw new Error("Impossibile preparare l'immagine.");
    context.imageSmoothingQuality = "high";
    context.fillStyle = "#fff";
    context.fillRect(0, 0, width, height);
    context.drawImage(bitmap, 0, 0, width, height);
    return toGray(context.getImageData(0, 0, width, height).data, width, height);
  } finally {
    bitmap.close();
  }
}

export const extractPoints = (image: Gray) => ask<Features>({ type: "extract", image }, [image.data.buffer]);

export interface Proposal extends Match {
  work: Work;
}

export interface Recognition {
  /** null: non l'ho riconosciuta */
  confidence: Confidence | null;
  /** la più probabile per prima */
  proposals: Proposal[];
}

/** Carica nel worker le immagini del museo, se non ci sono già. */
async function load(qid: string) {
  const base = await catalogDb();
  const museum = await base.get("museums", qid);
  const version = `${qid}/${museum?.ready}/${museum?.updatedAt}`;
  if (worker && loaded === version) return;
  const entries: Entry[] = (await base.getAllFromIndex("points", "museum", qid)).map(({ key, width, height, count, xy, desc }) => ({
    id: key,
    width,
    height,
    features: { count, xy, desc },
  }));
  if (!entries.length) throw new Error("Il catalogo di questo museo non ha ancora immagini.");
  await ask({ type: "load", entries });
  loaded = version;
}

let queue: Promise<unknown> = Promise.resolve();

/** Cerca la foto fra le opere del museo. Una richiesta alla volta. */
export function recognize(qid: string, photo: Blob, progress?: (done: number) => void): Promise<Recognition> {
  const run = queue.then(async () => {
    await load(qid);
    const image = await toGrayImage(photo, PHOTO_SIDE);
    const matches = await ask<Match[]>({ type: "search", image }, [image.data.buffer], progress);
    const base = await catalogDb();
    const proposals: Proposal[] = [];
    for (const match of matches.slice(0, 3)) {
      const work = await base.get("works", match.id);
      if (work) proposals.push({ ...match, work });
    }
    return { confidence: confidence(matches), proposals };
  });
  queue = run.catch(() => undefined);
  return run;
}
