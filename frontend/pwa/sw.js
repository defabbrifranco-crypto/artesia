// Service worker: a server acceso si leggono sempre i dati veri; a server spento
// si mostra l'ultima copia di ciò che è già stato aperto su questo dispositivo.
const CACHE = "artesia-__VERSION__";
const FILES = __FILES__;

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
