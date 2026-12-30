import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";

/** Nell'app compilata la pagina può caricare solo i propri file. In sviluppo servirebbe altro. */
function contentPolicy(): Plugin {
  // in rete si va solo per il catalogo delle opere; il worker del riconoscimento è nel programma
  const catalog = ["www.wikidata.org", "query.wikidata.org", "query-next.wikidata.org", "commons.wikimedia.org", "upload.wikimedia.org", "thumb.wikimedia.org"];
  const policy =
    "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; script-src 'self'; " +
    `connect-src 'self' ${catalog.map((host) => `https://${host}`).join(" ")}; worker-src 'self' blob:; ` +
    "font-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'";
  return {
    name: "artesia-content-policy",
    apply: "build",
    transformIndexHtml: () => [
      { tag: "meta", attrs: { "http-equiv": "Content-Security-Policy", content: policy }, injectTo: "head-prepend" },
    ],
  };
}

export default defineConfig({
  // percorsi relativi: nell'APK i file stanno in una sottocartella
  base: "./",
  plugins: [react(), contentPolicy()],
  build: { assetsInlineLimit: 0, chunkSizeWarningLimit: 900 },
});
