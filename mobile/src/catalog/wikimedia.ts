/*
 * Il catalogo libero: Wikidata dice quali opere sono in un museo, Wikimedia Commons ne ha le
 * immagini. Gratis e senza chiavi; in cambio chiedono di non correre e di identificarsi
 * (lo fa MainActivity, nel nome del programma). Queste sono le sole richieste in rete dell'app.
 */

export interface MuseumHit {
  qid: string;
  label: string;
  description: string;
  /** opere con un'immagine */
  works: number;
}

export interface ListedWork {
  qid: string;
  title: string;
  artist: string;
  date: string;
  /** nome del file su Wikimedia Commons */
  file: string;
}

export interface ImageInfo {
  url: string;
  page: string;
  license: string;
  credit: string;
}

const WIKIDATA = "https://www.wikidata.org/w/api.php";
/** Prima il servizio nuovo; se non risponde si ripiega sul vecchio, che resta acceso fino al 2027. */
const SPARQL = "https://query-next.wikidata.org/sparql";
const SPARQL_OLD = "https://query.wikidata.org/sparql";
const COMMONS = "https://commons.wikimedia.org/w/api.php";

/** Oltre questo numero si tengono le opere più note: sono quelle che si fotografano. */
export const MAX_WORKS = 2000;

/** `detail` dice quale sito non ha risposto e perché: una rete assente e un blocco della pagina restano indistinguibili. */
export class Offline extends Error {
  constructor(detail = "") {
    super("Non riesco a collegarmi a Wikimedia: controlla la connessione." + (detail ? ` (${detail})` : ""));
  }
}

/** Wikimedia ha continuato a chiedere di aspettare: non è un'immagine guasta, ci si ferma. */
export class Busy extends Error {
  constructor() {
    super("Wikimedia chiede di rallentare: riprova fra qualche minuto.");
  }
}

let pauseListener: ((seconds: number) => void) | null = null;

/** Chi scarica un catalogo ascolta le attese, per dirle sullo schermo invece di sembrare fermo. */
export const onPause = (listener: typeof pauseListener) => {
  pauseListener = listener;
};

export const wait = (ms: number, signal?: AbortSignal) =>
  new Promise<void>((resolve, reject) => {
    const timer = setTimeout(resolve, ms);
    signal?.addEventListener(
      "abort",
      () => {
        clearTimeout(timer);
        reject(new DOMException("Interrotto", "AbortError"));
      },
      { once: true },
    );
  });

const hostOf = (url: string) => {
  try {
    return new URL(url).host;
  } catch {
    return url;
  }
};

/** Richiesta con tempo massimo, nuovi tentativi e rispetto dell'invito a rallentare. */
export async function request(url: string, init: RequestInit = {}, signal?: AbortSignal): Promise<Response> {
  for (let attempt = 0; ; attempt++) {
    if (signal?.aborted) throw new DOMException("Interrotto", "AbortError");
    const controller = new AbortController();
    let timedOut = false;
    const stop = () => controller.abort();
    signal?.addEventListener("abort", stop);
    const timer = setTimeout(() => {
      timedOut = true;
      stop();
    }, 70_000);
    let response: Response;
    let body: Blob;
    try {
      response = await fetch(url, { ...init, signal: controller.signal });
      body = await response.blob();
    } catch (error) {
      if (signal?.aborted) throw error;
      if (attempt >= 2) {
        throw new Offline(`${hostOf(url)}: ${timedOut ? "nessuna risposta in 70 secondi" : "richiesta non riuscita o bloccata"}`);
      }
      await wait(2000 * (attempt + 1), signal);
      continue;
    } finally {
      clearTimeout(timer);
      signal?.removeEventListener("abort", stop);
    }
    if (response.status === 429 || response.status === 503) {
      if (attempt >= 5) throw new Busy();
      const asked = Number(response.headers.get("retry-after"));
      const seconds = Math.min(120, asked > 0 ? asked : 5 * 2 ** attempt);
      pauseListener?.(seconds);
      await wait(1000 * seconds, signal);
      continue;
    }
    // errori del servizio alle richieste di dati (POST): al massimo due nuovi tentativi, dopo 3 e 8 secondi
    if (init.method === "POST" && [500, 502, 504].includes(response.status) && attempt < 2) {
      await wait(attempt === 0 ? 3000 : 8000, signal);
      continue;
    }
    if (!response.ok) {
      const detail = (await body.text().catch(() => "")).replace(/\s+/g, " ").trim().slice(0, 200);
      throw new Error(`Wikimedia ha risposto con un errore (${response.status}) da ${hostOf(url)}${detail ? `: ${detail}` : ""}.`);
    }
    return new Response(body, { status: response.status, headers: response.headers });
  }
}

/**
 * Dal 2026 Commons indica le miniature su thumb.wikimedia.org; il vecchio indirizzo (stesso percorso su
 * upload.wikimedia.org) continua a rispondere. Se uno non va si prova l'altro, e si tiene quello buono.
 */
let oldThumbs = false;

export async function requestImage(url: string, signal?: AbortSignal): Promise<Response> {
  const old = url.replace("//thumb.wikimedia.org/", "//upload.wikimedia.org/");
  if (old === url) return request(url, {}, signal);
  const [first, second] = oldThumbs ? [old, url] : [url, old];
  try {
    return await request(first, {}, signal);
  } catch (error) {
    if (signal?.aborted || error instanceof Busy) throw error;
    try {
      const response = await request(second, {}, signal);
      oldThumbs = second === old;
      return response;
    } catch (other) {
      if (signal?.aborted || other instanceof Busy) throw other;
      // se uno dei due ha risposto, il guasto è di quell'immagine e non della rete
      throw error instanceof Offline ? other : error;
    }
  }
}

const api = async (base: string, params: Record<string, string>, signal?: AbortSignal) => {
  // `origin=*`: richiesta anonima da una pagina, senza cookie
  const body = new URLSearchParams({ format: "json", formatversion: "2", ...params });
  const response = await request(`${base}?origin=*`, { method: "POST", body }, signal);
  const data = await response.json();
  if (data.error) throw new Error(`Wikimedia: ${data.error.info ?? data.error.code}`);
  return data;
};

type Row = Record<string, { value: string } | undefined>;

async function ask(endpoint: string, query: string, signal?: AbortSignal): Promise<Row[]> {
  const body = new URLSearchParams({ query });
  const init = { method: "POST", headers: { Accept: "application/sparql-results+json" }, body };
  const response = await request(endpoint, init, signal);
  return (await response.json()).results.bindings;
}

async function sparql(query: string, signal?: AbortSignal): Promise<Row[]> {
  try {
    return await ask(SPARQL, query, signal);
  } catch (first) {
    if (signal?.aborted) throw first;
    console.warn("Il servizio nuovo non risponde, provo il vecchio", first);
    try {
      return await ask(SPARQL_OLD, query, signal);
    } catch (second) {
      if (signal?.aborted) throw second;
      const why = (error: unknown) => (error instanceof Error ? error.message : String(error));
      throw new Error(`${why(first)} Provato anche l'indirizzo vecchio: ${why(second)}`);
    }
  }
}

const entity = (value: string | undefined) => /\/entity\/(Q\d+)$/.exec(value ?? "")?.[1] ?? "";

/** Opere del museo `of` o di una sua parte (i grandi musei sono divisi in dipartimenti). */
const inside = (of: string) => `{ ?w wdt:P195|wdt:P276 ${of} } UNION { ?part wdt:P361 ${of} . ?w wdt:P195|wdt:P276 ?part }`;

/** I musei (o le chiese, i palazzi…) che corrispondono al nome, con quante opere hanno. */
export async function findMuseums(name: string, signal?: AbortSignal): Promise<MuseumHit[]> {
  const found = new Map<string, { label: string; description: string }>();
  const direct = await api(WIKIDATA, { action: "wbsearchentities", search: name, language: "it", uselang: "it", type: "item", limit: "12" }, signal);
  for (const hit of direct.search ?? []) found.set(hit.id, { label: hit.label ?? hit.id, description: hit.description ?? "" });
  if (found.size < 3) {
    // il nome non è l'inizio di quello ufficiale: si cerca fra tutte le parole
    const loose = await api(WIKIDATA, { action: "query", list: "search", srsearch: name, srlimit: "12" }, signal);
    const ids: string[] = (loose.query?.search ?? []).map((hit: { title: string }) => hit.title).filter((id: string) => !found.has(id));
    if (ids.length) {
      const more = await api(WIKIDATA, { action: "wbgetentities", ids: ids.join("|"), props: "labels|descriptions", languages: "it|en" }, signal);
      for (const id of ids) {
        const item = more.entities?.[id];
        const label = item?.labels?.it?.value ?? item?.labels?.en?.value;
        if (label) found.set(id, { label, description: item.descriptions?.it?.value ?? item.descriptions?.en?.value ?? "" });
      }
    }
  }
  if (!found.size) return [];
  const values = [...found.keys()].map((id) => `wd:${id}`).join(" ");
  const rows = await sparql(
    `SELECT ?m (COUNT(DISTINCT ?w) AS ?n) WHERE { VALUES ?m { ${values} } ${inside("?m")} ?w wdt:P18 [] . } GROUP BY ?m`,
    signal,
  );
  const counts = new Map(rows.map((row) => [entity(row.m?.value), Number(row.n?.value ?? 0)]));
  return [...found]
    .map(([qid, hit]) => ({ qid, ...hit, works: counts.get(qid) ?? 0 }))
    .filter((hit) => hit.works > 0);
}

const ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX", "XXI"];

/** La data solo con la precisione che ha davvero: un anno, un decennio o un secolo. */
function dating(value: string | undefined, precision: string | undefined): string {
  const match = /^\+?(-?\d+)-/.exec(value ?? "");
  if (!match) return "";
  const year = Math.abs(Number(match[1]));
  const before = match[1].startsWith("-") ? " a.C." : "";
  const exact = Number(precision);
  if (exact >= 9) return `${year}${before}`;
  if (exact === 8) return `anni ${Math.floor(year / 10) * 10}${before}`;
  if (exact === 7) {
    const century = Math.ceil(year / 100);
    return ROMAN[century] ? `${ROMAN[century]} secolo${before}` : "";
  }
  return "";
}

/** Le opere del museo che hanno un'immagine, le più note per prime. */
export async function listWorks(museum: string, signal?: AbortSignal): Promise<ListedWork[]> {
  if (!/^Q\d+$/.test(museum)) throw new Error("Museo non valido.");
  const rows = await sparql(
    `SELECT ?w ?wLabel ?image ?creator ?creatorLabel ?date ?precision ?links WHERE {
  { SELECT DISTINCT ?w ?links WHERE { ${inside(`wd:${museum}`)} ?w wdt:P18 [] ; wikibase:sitelinks ?links . } ORDER BY DESC(?links) LIMIT ${MAX_WORKS} }
  ?w wdt:P18 ?image .
  OPTIONAL { ?w wdt:P170 ?creator . }
  OPTIONAL { ?w p:P571 ?when . ?when a wikibase:BestRank ; psv:P571 ?moment . ?moment wikibase:timeValue ?date ; wikibase:timePrecision ?precision . }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "it,en,mul". }
}`,
    signal,
  );
  const works = new Map<string, ListedWork & { links: number; artists: string[] }>();
  for (const row of rows) {
    const qid = entity(row.w?.value);
    const image = row.image?.value;
    if (!qid || !image) continue;
    let work = works.get(qid);
    if (!work) {
      const label = row.wLabel?.value ?? "";
      works.set(
        qid,
        (work = {
          qid,
          // senza etichetta il servizio ripete il codice: non è un titolo
          title: label === qid ? "" : label,
          artist: "",
          artists: [],
          date: dating(row.date?.value, row.precision?.value),
          file: decodeURIComponent(image.slice(image.lastIndexOf("/") + 1)).replaceAll("_", " "),
          links: Number(row.links?.value ?? 0),
        }),
      );
    }
    // «autore sconosciuto» non ha un codice Q
    const creator = entity(row.creator?.value);
    const name = row.creatorLabel?.value;
    if (creator && name && name !== creator && !work.artists.includes(name)) work.artists.push(name);
  }
  return [...works.values()]
    .sort((a, b) => b.links - a.links)
    .map(({ qid, title, artists, date, file }) => ({ qid, title, artist: artists.slice(0, 3).join(", "), date, file }));
}

const plain = (html: string | undefined) =>
  html ? (new DOMParser().parseFromString(html, "text/html").body.textContent ?? "").replace(/\s+/g, " ").trim().slice(0, 120) : "";

/** Indirizzo della miniatura, pagina e licenza di al massimo 50 immagini per volta. */
export async function imageInfo(files: string[], signal?: AbortSignal): Promise<Map<string, ImageInfo>> {
  const data = await api(
    COMMONS,
    {
      action: "query",
      prop: "imageinfo",
      iiprop: "url|size|extmetadata",
      iiurlwidth: "330",
      iiextmetadatafilter: "LicenseShortName|Artist",
      titles: files.map((file) => `File:${file}`).join("|"),
    },
    signal,
  );
  const renamed = new Map<string, string>((data.query?.normalized ?? []).map((n: { to: string; from: string }) => [n.to, n.from]));
  const result = new Map<string, ImageInfo>();
  for (const page of data.query?.pages ?? []) {
    const info = page.imageinfo?.[0];
    if (!info?.thumburl) continue;
    // i quadri molto larghi, a 330 pixel, resterebbero senza dettagli: si usa la misura da 500
    const wide = info.width > 500 && info.width / info.height > 1.4;
    result.set((renamed.get(page.title) ?? page.title).replace(/^File:/, ""), {
      url: wide ? String(info.thumburl).replace(/330px-([^/]*)$/, "500px-$1") : info.thumburl,
      page: info.descriptionurl ?? "",
      license: plain(info.extmetadata?.LicenseShortName?.value),
      credit: plain(info.extmetadata?.Artist?.value),
    });
  }
  return result;
}
