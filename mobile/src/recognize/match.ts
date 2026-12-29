/*
 * Confronto fra la foto e le immagini di un museo. Prima si cercano punti simili, poi si
 * controlla che stiano tutti al posto giusto: un quadro fotografato di sbieco si sovrappone
 * alla sua immagine con una sola trasformazione prospettica (omografia). Punti simili per caso
 * non si dispongono così, ed è questo che permette di dire «non la riconosco».
 */
import type { Features } from "./features";

export interface Entry {
  id: string;
  width: number;
  height: number;
  features: Features;
}

export interface Match {
  id: string;
  /** punti che coincidono in posizioni coerenti */
  score: number;
  /** angoli del quadro dentro la foto, in ordine: x0, y0, x1, y1… */
  quad: number[];
}

export type Confidence = "alta" | "media" | "bassa";

/** Sotto questo punteggio non si propone nulla. */
export const MIN_SCORE = 10;

/* ---------- punti simili ---------- */

function ones(v: number): number {
  v -= (v >>> 1) & 0x55555555;
  v = (v & 0x33333333) + ((v >>> 2) & 0x33333333);
  return Math.imul((v + (v >>> 4)) & 0x0f0f0f0f, 0x01010101) >>> 24;
}

/**
 * Per ogni punto della foto cerca il più simile nell'immagine e lo tiene solo se è nettamente
 * meglio del secondo (preso in un altro posto). Restituisce coppie [foto, immagine, …].
 */
export function pairs(photo: Features, image: Features, photoLimit = photo.count, imageLimit = image.count): number[] {
  const a = photo.desc;
  const b = image.desc;
  const xy = image.xy;
  const rows = Math.min(photoLimit, photo.count);
  const columns = Math.min(imageLimit, image.count);
  const chosen = new Int32Array(columns).fill(-1);
  const distance = new Int32Array(columns).fill(257);
  for (let i = 0, o = 0; i < rows; i++, o += 8) {
    const a0 = a[o];
    const a1 = a[o + 1];
    const a2 = a[o + 2];
    const a3 = a[o + 3];
    let first = 257;
    let second = 257;
    let best = -1;
    for (let j = 0, p = 0; j < columns; j++, p += 8) {
      let d = ones(a0 ^ b[p]) + ones(a1 ^ b[p + 1]) + ones(a2 ^ b[p + 2]) + ones(a3 ^ b[p + 3]);
      // già peggio del secondo a metà strada: inutile continuare
      if (d >= second) continue;
      d += ones(a[o + 4] ^ b[p + 4]) + ones(a[o + 5] ^ b[p + 5]) + ones(a[o + 6] ^ b[p + 6]) + ones(a[o + 7] ^ b[p + 7]);
      if (d >= second) continue;
      // lo stesso particolare visto a due scale non fa concorrenza a se stesso
      const samePlace = best >= 0 && Math.abs(xy[2 * j] - xy[2 * best]) < 4 && Math.abs(xy[2 * j + 1] - xy[2 * best + 1]) < 4;
      if (d < first) {
        if (!samePlace) second = first;
        first = d;
        best = j;
      } else if (!samePlace) second = d;
    }
    if (best >= 0 && first <= 64 && first < 0.82 * second && first < distance[best]) {
      distance[best] = first;
      chosen[best] = i;
    }
  }
  const out: number[] = [];
  for (let j = 0; j < columns; j++) if (chosen[j] >= 0) out.push(chosen[j], j);
  return out;
}

/* ---------- omografia ---------- */

/** Sistema lineare 8×8 per eliminazione di Gauss; false se è degenere. */
function solve(m: Float64Array, out: Float64Array): boolean {
  // m è 8 righe × 9 colonne (l'ultima è il termine noto)
  for (let col = 0; col < 8; col++) {
    let pivot = col;
    for (let row = col + 1; row < 8; row++) {
      if (Math.abs(m[row * 9 + col]) > Math.abs(m[pivot * 9 + col])) pivot = row;
    }
    if (Math.abs(m[pivot * 9 + col]) < 1e-9) return false;
    if (pivot !== col) {
      for (let k = col; k < 9; k++) {
        const swap = m[col * 9 + k];
        m[col * 9 + k] = m[pivot * 9 + k];
        m[pivot * 9 + k] = swap;
      }
    }
    for (let row = col + 1; row < 8; row++) {
      const factor = m[row * 9 + col] / m[col * 9 + col];
      for (let k = col; k < 9; k++) m[row * 9 + k] -= factor * m[col * 9 + k];
    }
  }
  for (let row = 7; row >= 0; row--) {
    let value = m[row * 9 + 8];
    for (let k = row + 1; k < 8; k++) value -= m[row * 9 + k] * out[k];
    out[row] = value / m[row * 9 + row];
  }
  return true;
}

/** Punti [x, y, …] centrati e scalati: i conti vengono molto più stabili. */
function normalise(points: Float64Array) {
  const n = points.length / 2;
  let cx = 0;
  let cy = 0;
  for (let i = 0; i < n; i++) {
    cx += points[2 * i] / n;
    cy += points[2 * i + 1] / n;
  }
  let spread = 0;
  for (let i = 0; i < n; i++) spread += Math.hypot(points[2 * i] - cx, points[2 * i + 1] - cy) / n;
  const scale = Math.SQRT2 / (spread || 1);
  const out = new Float64Array(points.length);
  for (let i = 0; i < n; i++) {
    out[2 * i] = (points[2 * i] - cx) * scale;
    out[2 * i + 1] = (points[2 * i + 1] - cy) * scale;
  }
  return { out, cx, cy, scale };
}

/** La trasformazione che porta i punti scelti di `from` su quelli di `to` (ai minimi quadrati). */
function fit(from: Float64Array, to: Float64Array, chosen: number[]): Float64Array | null {
  const system = new Float64Array(72);
  const row = new Float64Array(9);
  const add = () => {
    for (let r = 0; r < 8; r++) {
      if (!row[r]) continue;
      for (let c = 0; c < 9; c++) system[r * 9 + c] += row[r] * row[c];
    }
  };
  for (const i of chosen) {
    const x = from[2 * i];
    const y = from[2 * i + 1];
    const u = to[2 * i];
    const v = to[2 * i + 1];
    row.set([x, y, 1, 0, 0, 0, -x * u, -y * u, u]);
    add();
    row.set([0, 0, 0, x, y, 1, -x * v, -y * v, v]);
    add();
  }
  const h = new Float64Array(8);
  return solve(system, h) ? h : null;
}

/** Il rettangolo dell'immagine, portato nella foto, deve restare un quadrilatero plausibile. */
function outline(
  h: Float64Array,
  image: { width: number; height: number },
  from: { cx: number; cy: number; scale: number },
  to: { cx: number; cy: number; scale: number },
  photoArea: number,
): number[] | null {
  const quad: number[] = [];
  for (const [px, py] of [[0, 0], [image.width, 0], [image.width, image.height], [0, image.height]]) {
    const x = (px - from.cx) * from.scale;
    const y = (py - from.cy) * from.scale;
    const w = h[6] * x + h[7] * y + 1;
    if (w <= 0.05) return null;
    quad.push((h[0] * x + h[1] * y + h[2]) / w / to.scale + to.cx, (h[3] * x + h[4] * y + h[5]) / w / to.scale + to.cy);
  }
  let area = 0;
  const sides: number[] = [];
  for (let i = 0; i < 4; i++) {
    const ax = quad[2 * i];
    const ay = quad[2 * i + 1];
    const bx = quad[(2 * i + 2) % 8];
    const by = quad[(2 * i + 3) % 8];
    const cx = quad[(2 * i + 4) % 8];
    const cy = quad[(2 * i + 5) % 8];
    // convesso e non specchiato: a ogni angolo si gira dalla stessa parte
    if ((bx - ax) * (cy - by) - (by - ay) * (cx - bx) <= 0) return null;
    area += (ax * by - bx * ay) / 2;
    sides.push(Math.hypot(bx - ax, by - ay));
  }
  const [top, right, bottom, left] = sides;
  if (area < 0.02 * photoArea || area > 6 * photoArea) return null;
  if (top > 2.8 * bottom || bottom > 2.8 * top || left > 2.8 * right || right > 2.8 * left) return null;
  const shape = (top + bottom) / (left + right) / (image.width / image.height);
  return shape > 0.35 && shape < 2.8 ? quad : null;
}

/**
 * Controllo geometrico (RANSAC): quante coppie sono spiegate da una sola omografia.
 * Il punteggio conta i punti distinti; zero se la disposizione non è credibile.
 */
export function verify(
  found: number[],
  photo: Features,
  photoSize: { width: number; height: number },
  entry: Entry,
): { score: number; quad: number[] } | null {
  const n = found.length / 2;
  if (n < MIN_SCORE) return null;
  const source = new Float64Array(2 * n);
  const target = new Float64Array(2 * n);
  for (let i = 0; i < n; i++) {
    const q = found[2 * i];
    const r = found[2 * i + 1];
    source[2 * i] = entry.features.xy[2 * r];
    source[2 * i + 1] = entry.features.xy[2 * r + 1];
    target[2 * i] = photo.xy[2 * q];
    target[2 * i + 1] = photo.xy[2 * q + 1];
  }
  const from = normalise(source);
  const to = normalise(target);
  const photoArea = photoSize.width * photoSize.height;
  const tolerance = Math.max(3, 0.007 * Math.max(photoSize.width, photoSize.height)) * to.scale;
  const limit = tolerance * tolerance;

  const agreeing = (h: Float64Array) => {
    const list: number[] = [];
    for (let i = 0; i < n; i++) {
      const x = from.out[2 * i];
      const y = from.out[2 * i + 1];
      const w = h[6] * x + h[7] * y + 1;
      if (w <= 0) continue;
      const dx = (h[0] * x + h[1] * y + h[2]) / w - to.out[2 * i];
      const dy = (h[3] * x + h[4] * y + h[5]) / w - to.out[2 * i + 1];
      if (dx * dx + dy * dy < limit) list.push(i);
    }
    return list;
  };

  let seed = 12345;
  const pick = () => {
    seed = (Math.imul(seed, 1103515245) + 12345) >>> 0;
    return (seed >>> 8) % n;
  };
  // tre punti quasi in fila non definiscono nulla
  const flat = (p: Float64Array, a: number, b: number, c: number) =>
    Math.abs((p[2 * b] - p[2 * a]) * (p[2 * c + 1] - p[2 * a + 1]) - (p[2 * b + 1] - p[2 * a + 1]) * (p[2 * c] - p[2 * a])) < 0.02;

  let best: number[] = [];
  let bestModel: Float64Array | null = null;
  let rounds = 1500;
  for (let round = 0; round < rounds; round++) {
    const s = [pick(), pick(), pick(), pick()];
    if (new Set(s).size < 4) continue;
    if (flat(from.out, s[0], s[1], s[2]) || flat(from.out, s[0], s[1], s[3]) || flat(from.out, s[0], s[2], s[3]) || flat(from.out, s[1], s[2], s[3])) continue;
    const h = fit(from.out, to.out, s);
    if (!h || !outline(h, entry, from, to, photoArea)) continue;
    const list = agreeing(h);
    if (list.length > best.length) {
      best = list;
      bestModel = h;
      const share = Math.min(0.99, list.length / n);
      rounds = Math.min(rounds, Math.max(100, Math.ceil(Math.log(0.002) / Math.log(1 - share ** 4))));
    }
  }
  if (!bestModel || best.length < 6) return null;
  // si ricalcola la trasformazione con tutti i punti d'accordo
  for (let pass = 0; pass < 2; pass++) {
    const h = fit(from.out, to.out, best);
    if (!h || !outline(h, entry, from, to, photoArea)) break;
    const list = agreeing(h);
    if (list.length < best.length) break;
    best = list;
    bestModel = h;
  }
  const quad = outline(bestModel, entry, from, to, photoArea);
  if (!quad) return null;

  // lo stesso particolare contato a più scale vale una volta sola
  const seen = new Set<string>();
  const taken = new Set<string>();
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  let score = 0;
  for (const i of best) {
    const here = `${Math.round(target[2 * i] / 4)},${Math.round(target[2 * i + 1] / 4)}`;
    const there = `${Math.round(source[2 * i] / 4)},${Math.round(source[2 * i + 1] / 4)}`;
    if (seen.has(here) || taken.has(there)) continue;
    seen.add(here);
    taken.add(there);
    score++;
    minX = Math.min(minX, source[2 * i]);
    maxX = Math.max(maxX, source[2 * i]);
    minY = Math.min(minY, source[2 * i + 1]);
    maxY = Math.max(maxY, source[2 * i + 1]);
  }
  // punti tutti raccolti in un angolino: non basta per riconoscere un quadro
  if ((maxX - minX) * (maxY - minY) < 0.04 * entry.width * entry.height) return null;
  return { score, quad };
}

/* ---------- ricerca in tutto il museo ---------- */

/**
 * Confronta la foto con tutte le immagini. Con un museo grande fa prima una scrematura veloce
 * con pochi punti e poi il controllo completo sulle più promettenti.
 */
export function search(
  photo: Features,
  photoSize: { width: number; height: number },
  entries: Entry[],
  progress?: (done: number) => void,
): Match[] {
  let candidates = entries;
  const rough = entries.length > 60;
  if (rough) {
    const votes = entries.map((entry, i) => {
      if (i % 50 === 0) progress?.((0.6 * i) / entries.length);
      return { entry, votes: pairs(photo, entry.features, 350, 200).length };
    });
    votes.sort((x, y) => y.votes - x.votes);
    candidates = votes.slice(0, 50).map((v) => v.entry);
  }
  const results: Match[] = [];
  candidates.forEach((entry, i) => {
    if (i % 10 === 0) progress?.((rough ? 0.6 : 0) + ((rough ? 0.4 : 1) * i) / candidates.length);
    const found = verify(pairs(photo, entry.features), photo, photoSize, entry);
    if (found && found.score >= MIN_SCORE) results.push({ id: entry.id, ...found });
  });
  return results.sort((x, y) => y.score - x.score);
}

/** Quanto fidarsi del primo risultato, anche in confronto al secondo. */
export function confidence(results: Match[]): Confidence | null {
  if (!results.length) return null;
  const [first, second] = [results[0].score, results[1]?.score ?? 0];
  if (first >= 25 && first >= 2 * second) return "alta";
  if (first >= 16 && first >= 1.4 * second) return "media";
  return "bassa";
}
