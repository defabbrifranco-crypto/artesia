/*
 * I cataloghi scaricati stanno in un archivio a parte: si possono cancellare e rifare senza
 * toccare visite e opere, e non finiscono nel file per il PC.
 */
import { openDB, type DBSchema, type IDBPDatabase } from "idb";
import type { ListedWork } from "./wikimedia";

export interface Museum {
  qid: string;
  label: string;
  /** opere in elenco */
  total: number;
  /** opere pronte per il confronto */
  ready: number;
  /** immagini che non si sono potute scaricare */
  skipped: number;
  /** versione del calcolo dei punti: se cambia, le immagini vanno rielaborate */
  engine: number;
  updatedAt: string;
}

export interface Work extends ListedWork {
  key: string;
  museum: string;
  state: "todo" | "done" | "failed";
  page?: string;
  license?: string;
  credit?: string;
  /** quando è stata scaricata */
  consulted?: string;
}

export interface Points {
  key: string;
  museum: string;
  width: number;
  height: number;
  count: number;
  xy: Float32Array;
  desc: Uint32Array;
}

interface Schema extends DBSchema {
  museums: { key: string; value: Museum };
  works: { key: string; value: Work; indexes: { museum: string } };
  points: { key: string; value: Points; indexes: { museum: string } };
  thumbs: { key: string; value: { key: string; museum: string; blob: Blob }; indexes: { museum: string } };
  /** quale catalogo vale per ogni scheda museo dell'app */
  links: { key: string; value: { card: string; qid: string } };
}

let opened: Promise<IDBPDatabase<Schema>> | undefined;

export function catalogDb(): Promise<IDBPDatabase<Schema>> {
  opened ??= openDB<Schema>("artesia-cataloghi", 1, {
    upgrade(database) {
      database.createObjectStore("museums", { keyPath: "qid" });
      for (const name of ["works", "points", "thumbs"] as const) {
        database.createObjectStore(name, { keyPath: "key" }).createIndex("museum", "museum");
      }
      database.createObjectStore("links", { keyPath: "card" });
    },
  });
  return opened;
}
