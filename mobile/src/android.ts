/*
 * Il ponte con l'app Android (vedi android/…/MainActivity.java). In un browser normale
 * il ponte non c'è: i file si scaricano.
 */
import { writeArchive } from "./transfer";

interface Bridge {
  begin(name: string): void;
  write(base64: string): void;
  finish(action: string): void;
  recovered(): string;
  version(): string;
  /** tiene lo schermo acceso mentre si scarica un catalogo */
  keepAwake?(on: boolean): void;
}

declare global {
  interface Window {
    ArtesiaAndroid?: Bridge;
    artesiaFileDone?: (ok: boolean, message: string) => void;
    artesiaBack?: () => boolean;
    artesiaRecovered?: () => void;
    artesiaShared?: () => void;
  }
}

export const inApp = () => Boolean(window.ArtesiaAndroid);

function toBase64(bytes: Uint8Array): string {
  let text = "";
  for (let i = 0; i < bytes.length; i += 0x8000) text += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(text);
}

export const archiveName = () => {
  const d = new Date();
  const two = (n: number) => String(n).padStart(2, "0");
  return `artesia-dal-telefono-${d.getFullYear()}${two(d.getMonth() + 1)}${two(d.getDate())}-${two(d.getHours())}${two(d.getMinutes())}.zip`;
};

/**
 * Prepara l'archivio per il PC e lo consegna: condivisione o salvataggio. `delivered` è
 * chiamata solo se il file è stato salvato o se è stata scelta un'app a cui darlo.
 * Restituisce un eventuale messaggio da mostrare.
 */
export async function sendArchive(action: "share" | "save", delivered: () => void): Promise<string> {
  const name = archiveName();
  const bridge = window.ArtesiaAndroid;
  if (!bridge) return download(name, delivered);

  bridge.begin(name);
  let parts: Uint8Array[] = [];
  let size = 0;
  const flush = () => {
    if (!size) return;
    const joined = new Uint8Array(size);
    let at = 0;
    for (const part of parts) {
      joined.set(part, at);
      at += part.length;
    }
    bridge.write(toBase64(joined));
    parts = [];
    size = 0;
  };
  await writeArchive((chunk) => {
    parts.push(chunk.slice());
    size += chunk.length;
    if (size >= 700_000) flush();
  });
  flush();
  return new Promise((resolve) => {
    window.artesiaShared = delivered;
    window.artesiaFileDone = (ok, message) => {
      if (ok && action === "save") delivered();
      resolve(message);
    };
    bridge.finish(action);
  });
}

/** Passa la foto a un'altra app, per esempio Google Lens, per cercarla in rete. */
export async function lookUp(photo: Blob): Promise<string> {
  const bridge = window.ArtesiaAndroid;
  if (!bridge) return "";
  bridge.begin("artesia-opera.jpg");
  bridge.write(toBase64(new Uint8Array(await photo.arrayBuffer())));
  return new Promise((resolve) => {
    window.artesiaFileDone = (_ok, message) => resolve(message);
    bridge.finish("look");
  });
}

async function download(name: string, delivered: () => void): Promise<string> {
  const parts: Uint8Array<ArrayBuffer>[] = [];
  await writeArchive((chunk) => parts.push(chunk.slice()));
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob(parts, { type: "application/zip" }));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 60_000);
  delivered();
  return `Scaricato: ${name}`;
}
