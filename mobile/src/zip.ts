/* Lettura di uno ZIP un file alla volta: l'archivio del PC con le foto può essere grande. */
import { inflateSync } from "fflate";

export type ZipEntries = Map<string, () => Promise<Uint8Array<ArrayBuffer>>>;

const bytes = async (file: Blob, start: number, length: number) =>
  new Uint8Array(await file.slice(start, start + length).arrayBuffer());

export async function readZip(file: Blob): Promise<ZipEntries> {
  const broken = () => new Error("Il file è danneggiato o non è un archivio di ARTESIA.");
  // in coda allo ZIP c'è l'indice; prima del suo segnaposto può esserci un commento fino a 64 kB
  const tailStart = Math.max(0, file.size - 65557);
  const tail = await bytes(file, tailStart, file.size - tailStart);
  const view = new DataView(tail.buffer);
  let end = tail.length - 22;
  while (end >= 0 && view.getUint32(end, true) !== 0x06054b50) end--;
  if (end < 0) throw broken();
  const count = view.getUint16(end + 10, true);
  const directoryBytes = await bytes(file, view.getUint32(end + 16, true), view.getUint32(end + 12, true));
  const directory = new DataView(directoryBytes.buffer);

  const entries: ZipEntries = new Map();
  let at = 0;
  for (let i = 0; i < count; i++) {
    if (at + 46 > directoryBytes.length || directory.getUint32(at, true) !== 0x02014b50) throw broken();
    const method = directory.getUint16(at + 10, true);
    const size = directory.getUint32(at + 20, true);
    const nameLength = directory.getUint16(at + 28, true);
    const local = directory.getUint32(at + 42, true);
    const name = new TextDecoder().decode(directoryBytes.subarray(at + 46, at + 46 + nameLength));
    at += 46 + nameLength + directory.getUint16(at + 30, true) + directory.getUint16(at + 32, true);
    entries.set(name, async () => {
      const header = new DataView((await bytes(file, local, 30)).buffer);
      const start = local + 30 + header.getUint16(26, true) + header.getUint16(28, true);
      const data = await bytes(file, start, size);
      if (method === 0) return data;
      if (method === 8) return inflateSync(data) as Uint8Array<ArrayBuffer>;
      throw broken();
    });
  }
  return entries;
}
