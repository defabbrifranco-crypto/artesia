/*
 * Punti caratteristici di un'immagine, sul modello di ORB: angoli FAST a più scale, orientamento
 * dal baricentro della luce e, per ogni punto, 256 confronti di luminosità. Scritto qui per non
 * portarsi dietro una libreria di diversi megabyte. Non tocca la pagina: gira anche in un worker.
 */

export interface Gray {
  data: Uint8Array;
  width: number;
  height: number;
}

export interface Features {
  /** numero di punti */
  count: number;
  /** x, y nelle coordinate dell'immagine di partenza; i più utili per primi */
  xy: Float32Array;
  /** 8 parole da 32 bit per punto */
  desc: Uint32Array;
}

/** Va aumentato se cambia il calcolo dei descrittori: quelli già salvati non valgono più. */
export const FEATURES_VERSION = 1;

const SCALE = 1.25;
const LEVELS = 8;
/** margine entro cui non si cercano punti: ci deve stare il cerchio dell'orientamento */
const BORDER = 16;
const BINS = 30;
const STEP = (2 * Math.PI) / BINS;

/* ---------- immagini ---------- */

export function toGray(rgba: Uint8ClampedArray | Uint8Array, width: number, height: number): Gray {
  const data = new Uint8Array(width * height);
  for (let i = 0, j = 0; i < data.length; i++, j += 4) {
    data[i] = (rgba[j] * 77 + rgba[j + 1] * 150 + rgba[j + 2] * 29) >> 8;
  }
  return { data, width, height };
}

/** Riduzione bilineare, usata per passi piccoli (da un livello al successivo). */
function resize(image: Gray, width: number, height: number): Gray {
  const data = new Uint8Array(width * height);
  const sx = image.width / width;
  const sy = image.height / height;
  for (let y = 0; y < height; y++) {
    const fy = Math.min(image.height - 1, Math.max(0, (y + 0.5) * sy - 0.5));
    const y0 = Math.floor(fy);
    const y1 = Math.min(image.height - 1, y0 + 1);
    const wy = fy - y0;
    for (let x = 0; x < width; x++) {
      const fx = Math.min(image.width - 1, Math.max(0, (x + 0.5) * sx - 0.5));
      const x0 = Math.floor(fx);
      const x1 = Math.min(image.width - 1, x0 + 1);
      const wx = fx - x0;
      const top = image.data[y0 * image.width + x0] * (1 - wx) + image.data[y0 * image.width + x1] * wx;
      const bottom = image.data[y1 * image.width + x0] * (1 - wx) + image.data[y1 * image.width + x1] * wx;
      data[y * width + x] = top * (1 - wy) + bottom * wy + 0.5;
    }
  }
  return { data, width, height };
}

/** Sfocatura 5×5 (pesi 1 4 6 4 1): i confronti non devono dipendere dal rumore del singolo pixel. */
function blur({ data, width, height }: Gray): Uint8Array {
  const middle = new Uint16Array(width * height);
  for (let y = 0; y < height; y++) {
    const row = y * width;
    for (let x = 0; x < width; x++) {
      const a = data[row + Math.max(0, x - 2)];
      const b = data[row + Math.max(0, x - 1)];
      const c = data[row + x];
      const d = data[row + Math.min(width - 1, x + 1)];
      const e = data[row + Math.min(width - 1, x + 2)];
      middle[row + x] = a + 4 * b + 6 * c + 4 * d + e;
    }
  }
  const out = new Uint8Array(width * height);
  for (let y = 0; y < height; y++) {
    const r0 = Math.max(0, y - 2) * width;
    const r1 = Math.max(0, y - 1) * width;
    const r2 = y * width;
    const r3 = Math.min(height - 1, y + 1) * width;
    const r4 = Math.min(height - 1, y + 2) * width;
    for (let x = 0; x < width; x++) {
      out[r2 + x] = (middle[r0 + x] + 4 * middle[r1 + x] + 6 * middle[r2 + x] + 4 * middle[r3 + x] + middle[r4 + x] + 128) >> 8;
    }
  }
  return out;
}

/* ---------- angoli ---------- */

const CIRCLE_X = [0, 1, 2, 3, 3, 3, 2, 1, 0, -1, -2, -3, -3, -3, -2, -1];
const CIRCLE_Y = [-3, -3, -2, -1, 0, 1, 2, 3, 3, 3, 2, 1, 0, -1, -2, -3];

/** Per ogni combinazione dei 16 punti del cerchio: ce ne sono 9 consecutivi? */
const ARC = (() => {
  const table = new Uint8Array(65536);
  for (let mask = 0; mask < 65536; mask++) {
    for (let i = 0, run = 0; i < 25; i++) {
      run = (mask >> (i % 16)) & 1 ? run + 1 : 0;
      if (run >= 9) {
        table[mask] = 1;
        break;
      }
    }
  }
  return table;
})();

/** Angoli FAST-9, tenendo solo il più netto fra i vicini. */
function corners({ data, width, height }: Gray, threshold: number): number[] {
  const score = new Int32Array(width * height);
  const around = CIRCLE_X.map((dx, i) => CIRCLE_Y[i] * width + dx);
  const found: number[] = [];
  for (let y = BORDER; y < height - BORDER; y++) {
    for (let x = BORDER, p = y * width + BORDER; x < width - BORDER; x++, p++) {
      const high = data[p] + threshold;
      const low = data[p] - threshold;
      // scarto veloce: fra i quattro punti cardinali almeno due devono concordare
      const north = data[p + around[0]];
      const east = data[p + around[4]];
      const south = data[p + around[8]];
      const west = data[p + around[12]];
      const above = Number(north > high) + Number(east > high) + Number(south > high) + Number(west > high);
      const below = Number(north < low) + Number(east < low) + Number(south < low) + Number(west < low);
      if (above < 2 && below < 2) continue;
      let bright = 0;
      let dark = 0;
      let brightness = 0;
      let darkness = 0;
      for (let i = 0; i < 16; i++) {
        const value = data[p + around[i]];
        if (value > high) {
          bright |= 1 << i;
          brightness += value - high;
        } else if (value < low) {
          dark |= 1 << i;
          darkness += low - value;
        }
      }
      if (ARC[bright]) score[p] = brightness + 1;
      else if (ARC[dark]) score[p] = darkness + 1;
      else continue;
      found.push(p);
    }
  }
  return found.filter((p) => {
    const v = score[p];
    return (
      v > score[p - 1] &&
      v >= score[p + 1] &&
      v > score[p - width] &&
      v >= score[p + width] &&
      v > score[p - width - 1] &&
      v >= score[p + width + 1] &&
      v > score[p - width + 1] &&
      v >= score[p + width - 1]
    );
  });
}

/** Risposta di Harris: quanto il punto è un vero angolo e non un bordo. */
function harris(data: Uint8Array, width: number, p: number): number {
  let a = 0;
  let b = 0;
  let c = 0;
  for (let dy = -3; dy <= 3; dy++) {
    for (let dx = -3; dx <= 3; dx++) {
      const q = p + dy * width + dx;
      const nw = data[q - width - 1];
      const ne = data[q - width + 1];
      const sw = data[q + width - 1];
      const se = data[q + width + 1];
      const ix = ne + 2 * data[q + 1] + se - nw - 2 * data[q - 1] - sw;
      const iy = sw + 2 * data[q + width] + se - nw - 2 * data[q - width] - ne;
      a += ix * ix;
      b += iy * iy;
      c += ix * iy;
    }
  }
  return a * b - c * c - 0.04 * (a + b) * (a + b);
}

/**
 * Sceglie i punti migliori senza ammucchiarli: si prende il migliore di ogni riquadro, poi il
 * secondo di ogni riquadro e così via. Senza questo, una cornice intagliata si prenderebbe tutto.
 */
function spread(points: number[], image: Gray, wanted: number): number[] {
  const cell = Math.max(8, Math.sqrt((image.width * image.height) / Math.max(1, wanted / 3)));
  const columns = Math.ceil(image.width / cell);
  const buckets = new Map<number, { p: number; response: number; rank: number }[]>();
  for (const p of points) {
    const x = p % image.width;
    const y = (p - x) / image.width;
    const key = Math.floor(y / cell) * columns + Math.floor(x / cell);
    let bucket = buckets.get(key);
    if (!bucket) buckets.set(key, (bucket = []));
    bucket.push({ p, response: harris(image.data, image.width, p), rank: 0 });
  }
  const all: { p: number; response: number; rank: number }[] = [];
  for (const bucket of buckets.values()) {
    bucket.sort((a, b) => b.response - a.response);
    bucket.forEach((point, rank) => {
      point.rank = rank;
      all.push(point);
    });
  }
  all.sort((a, b) => a.rank - b.rank || b.response - a.response);
  return all.slice(0, wanted).map((point) => point.p);
}

/* ---------- orientamento e descrittore ---------- */

/** semiampiezza di ogni riga del cerchio di raggio 15 */
const HALF = Array.from({ length: 16 }, (_, v) => Math.floor(Math.sqrt(15 * 15 - v * v)));

function direction(data: Uint8Array, width: number, p: number): number {
  let sx = 0;
  let sy = 0;
  for (let v = -15; v <= 15; v++) {
    const half = HALF[Math.abs(v)];
    let row = 0;
    for (let u = -half, q = p + v * width - half; u <= half; u++, q++) {
      const value = data[q];
      sx += u * value;
      row += value;
    }
    sy += v * row;
  }
  return Math.atan2(sy, sx);
}

/** 512 posizioni (256 coppie) attorno al punto, sempre le stesse, entro un raggio di 13 pixel. */
const PATTERN = (() => {
  let seed = 0x41525445;
  const random = () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const points: number[] = [];
  while (points.length < 1024) {
    const radius = Math.sqrt(-2 * Math.log(1 - random())) * 6.2;
    const angle = 2 * Math.PI * random();
    const x = Math.round(radius * Math.cos(angle));
    const y = Math.round(radius * Math.sin(angle));
    if (x * x + y * y <= 169) points.push(x, y);
  }
  return points;
})();

/** Lo stesso disegno ruotato, per ognuna delle direzioni possibili. */
const TURNED = Array.from({ length: BINS }, (_, bin) => {
  const cos = Math.cos(bin * STEP);
  const sin = Math.sin(bin * STEP);
  const turned = new Int8Array(1024);
  for (let i = 0; i < 1024; i += 2) {
    turned[i] = Math.round(cos * PATTERN[i] - sin * PATTERN[i + 1]);
    turned[i + 1] = Math.round(sin * PATTERN[i] + cos * PATTERN[i + 1]);
  }
  return turned;
});

/* ---------- tutto insieme ---------- */

/** Trova al massimo `wanted` punti, distribuiti fra le scale in proporzione alla superficie. */
export function extract(image: Gray, wanted: number): Features {
  const levels = [image];
  while (levels.length < LEVELS) {
    const last = levels[levels.length - 1];
    const width = Math.round(last.width / SCALE);
    const height = Math.round(last.height / SCALE);
    if (Math.min(width, height) < 2 * BORDER + 16) break;
    levels.push(resize(last, width, height));
  }
  // le scale piccole contano più della loro superficie: servono quando si fotografa da vicino
  const weight = (level: Gray) => Math.sqrt(level.width * level.height);
  const area = levels.reduce((sum, level) => sum + weight(level), 0);

  const picked: { level: number; p: number; order: number }[] = [];
  levels.forEach((level, index) => {
    const share = Math.ceil((wanted * weight(level)) / area);
    let found = corners(level, 20);
    // immagini morbide (sfumati, fondi scuri): si abbassa la soglia
    if (found.length < share * 2) found = corners(level, 7);
    spread(found, level, share).forEach((p, rank) => picked.push({ level: index, p, order: (rank + 0.5) / share }));
  });
  // i primi dell'elenco devono rappresentare tutte le scale
  picked.sort((a, b) => a.order - b.order);
  const count = Math.min(wanted, picked.length);

  const xy = new Float32Array(2 * count);
  const desc = new Uint32Array(8 * count);
  const smooth: (Uint8Array | undefined)[] = [];
  for (let k = 0; k < count; k++) {
    const { level: index, p } = picked[k];
    const level = levels[index];
    const x = p % level.width;
    const y = (p - x) / level.width;
    xy[2 * k] = ((x + 0.5) * image.width) / level.width - 0.5;
    xy[2 * k + 1] = ((y + 0.5) * image.height) / level.height - 0.5;
    const soft = (smooth[index] ??= blur(level));
    const bin = (Math.round(direction(level.data, level.width, p) / STEP) + BINS) % BINS;
    const pattern = TURNED[bin];
    for (let word = 0, i = 0; word < 8; word++) {
      let bits = 0;
      for (let bit = 0; bit < 32; bit++, i += 4) {
        const first = soft[p + pattern[i + 1] * level.width + pattern[i]];
        const second = soft[p + pattern[i + 3] * level.width + pattern[i + 2]];
        if (first < second) bits |= 1 << bit;
      }
      desc[8 * k + word] = bits;
    }
  }
  return { count, xy, desc };
}
