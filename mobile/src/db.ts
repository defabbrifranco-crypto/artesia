/* IndexedDB: tutto resta nel telefono. Le immagini stanno a parte, per caricare subito il resto. */
import { openDB, type DBSchema, type IDBPDatabase } from "idb";
import type { Card, Photo, Visit } from "./model";

interface Schema extends DBSchema {
  cards: { key: string; value: Card };
  visits: { key: string; value: Visit };
  photos: { key: string; value: Photo };
  large: { key: string; value: { uid: string; blob: Blob } };
  thumbs: { key: string; value: { uid: string; blob: Blob } };
}

let opened: Promise<IDBPDatabase<Schema>> | undefined;

export function db(): Promise<IDBPDatabase<Schema>> {
  opened ??= openDB<Schema>("artesia", 1, {
    upgrade(database) {
      for (const name of ["cards", "visits", "photos", "large", "thumbs"] as const) {
        database.createObjectStore(name, { keyPath: "uid" });
      }
    },
  });
  return opened;
}
