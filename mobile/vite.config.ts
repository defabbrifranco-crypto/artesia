import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";

/** Nell'app compilata la pagina può caricare solo i propri file. In sviluppo servirebbe altro. */
function contentPolicy(): Plugin {
  const policy =
    "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; script-src 'self'; " +
    "connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'";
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
