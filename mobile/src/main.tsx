import "@fontsource-variable/bodoni-moda/opsz.css";
import "@fontsource-variable/bodoni-moda/opsz-italic.css";
import "@fontsource-variable/source-sans-3/wght.css";
import "@fontsource-variable/source-sans-3/wght-italic.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { HashRouter } from "react-router-dom";
import { App } from "./App";
import { load } from "./store";
import "./styles.css";

// chiede al telefono di non liberare da solo lo spazio dell'app
void navigator.storage?.persist?.();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <HashRouter>
      <App />
    </HashRouter>
  </StrictMode>,
);

load().catch((error) => {
  console.error(error);
  document.getElementById("root")!.textContent = "Non riesco ad aprire l'archivio di ARTESIA sul telefono.";
});
