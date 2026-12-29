/* I conti del riconoscimento stanno fuori dalla pagina, così l'app resta reattiva. */
import { extract, type Features, type Gray } from "./features";
import { search, type Entry } from "./match";

export const REFERENCE_POINTS = 500;
const PHOTO_POINTS = 1000;

export type Request =
  | { id: number; type: "extract"; image: Gray }
  | { id: number; type: "load"; entries: Entry[] }
  | { id: number; type: "search"; image: Gray };

const scope = self as unknown as {
  onmessage: ((event: MessageEvent<Request>) => void) | null;
  postMessage(message: unknown, transfer?: Transferable[]): void;
};

let entries: Entry[] = [];

const give = (id: number, result: unknown, features?: Features) =>
  scope.postMessage({ id, result }, features ? [features.xy.buffer, features.desc.buffer] : []);

scope.onmessage = ({ data }) => {
  const { id } = data;
  try {
    if (data.type === "extract") {
      const features = extract(data.image, REFERENCE_POINTS);
      give(id, features, features);
    } else if (data.type === "load") {
      entries = data.entries;
      give(id, entries.length);
    } else {
      const features = extract(data.image, PHOTO_POINTS);
      give(id, search(features, data.image, entries, (progress) => scope.postMessage({ id, progress })));
    }
  } catch (error) {
    scope.postMessage({ id, error: error instanceof Error ? error.message : String(error) });
  }
};
