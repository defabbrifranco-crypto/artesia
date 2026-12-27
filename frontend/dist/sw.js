// Service worker: a server acceso si leggono sempre i dati veri; a server spento
// si mostra l'ultima copia di ciò che è già stato aperto su questo dispositivo.
const CACHE = "artesia-012ee8d9f813";
const FILES = [
  "/",
  "/manifest.webmanifest",
  "/icon.svg",
  "/assets/bodoni-moda-extra-opsz-italic-BKZxwtue.woff2",
  "/assets/bodoni-moda-extra-opsz-normal-DrrjbiMR.woff2",
  "/assets/bodoni-moda-latin-ext-opsz-italic-BlGeSOp8.woff2",
  "/assets/bodoni-moda-latin-ext-opsz-normal-aOrh2VEI.woff2",
  "/assets/bodoni-moda-latin-opsz-italic-B-zQbziw.woff2",
  "/assets/bodoni-moda-latin-opsz-normal-8dzZ0hQz.woff2",
  "/assets/index-AlH16aBo.js",
  "/assets/index-CyS2bRmA.css",
  "/assets/source-sans-3-extra-wght-italic-Cs_iZFgM.woff2",
  "/assets/source-sans-3-extra-wght-normal-lHLfbHo8.woff2",
  "/assets/source-sans-3-latin-ext-wght-italic-DVbv7x4T.woff2",
  "/assets/source-sans-3-latin-ext-wght-normal-hf_2iiC1.woff2",
  "/assets/source-sans-3-latin-wght-italic-BGtRNiQj.woff2",
  "/assets/source-sans-3-latin-wght-normal-B9mb3m04.woff2"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE)
      .then((cache) => cache.addAll(FILES))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
      .then(() => self.clients.claim()),
  );
});

async function fromNetwork(request, key) {
  const response = await fetch(request);
  if (response.status === 200) {
    const cache = await caches.open(CACHE);
    await cache.put(key, response.clone()).catch(() => {});
  }
  return response;
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  // accesso, backup ed esportazioni non si conservano
  if (url.pathname.startsWith("/api/auth/") || url.pathname.startsWith("/api/system/")) return;
  if (url.pathname.endsWith("/download")) return;

  // i file compilati cambiano nome quando cambiano: la copia va sempre bene
  if (url.pathname.startsWith("/assets/")) {
    event.respondWith(caches.match(request).then((hit) => hit ?? fromNetwork(request, request)));
    return;
  }
  // tutte le pagine dell'applicazione sono lo stesso index.html
  const key = request.mode === "navigate" && !url.pathname.startsWith("/api/") ? "/" : request;
  event.respondWith(
    fromNetwork(request, key).catch(async () => (await caches.match(key, { ignoreVary: true })) ?? Response.error()),
  );
});
