import react from "@vitejs/plugin-react";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { defineConfig, type Plugin } from "vite";

/** Scrive sw.js con l'elenco dei file compilati, così l'app si apre anche a server spento. */
function serviceWorker(): Plugin {
  return {
    name: "artesia-service-worker",
    apply: "build",
    generateBundle(_options, bundle) {
      // i caratteri per alfabeti non latini si scaricano solo se servono
      const built = Object.keys(bundle)
        .filter((file) => file !== "index.html" && !/-(cyrillic|greek|vietnamese|math|symbols)\b/.test(file))
        .map((file) => `/${file}`)
        .sort();
      const files = ["/", "/manifest.webmanifest", "/icon.svg", ...built];
      const template = readFileSync(new URL("./pwa/sw.js", import.meta.url), "utf8");
      const version = createHash("sha256").update(files.join() + template).digest("hex").slice(0, 12);
      const source = template.replace("__VERSION__", version).replace("__FILES__", JSON.stringify(files, null, 2));
      this.emitFile({ type: "asset", fileName: "sw.js", source });
    },
  };
}

export default defineConfig({
  plugins: [react(), serviceWorker()],
  // il server applica font-src 'self': i caratteri non vanno mai incorporati come data:
  build: { assetsInlineLimit: 0, chunkSizeWarningLimit: 900 },
  // in sviluppo le chiamate /api vanno al backend; Host resta quello di Vite,
  // così il controllo dell'origine le accetta
  server: { proxy: { "/api": { target: "http://127.0.0.1:8000", changeOrigin: false } } },
});
