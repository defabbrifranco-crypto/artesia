import { Download, FolderInput, Save, Share2 } from "lucide-react";
import { useEffect, useState } from "react";
import { inApp, sendArchive } from "../android";
import { removeCatalog, useCatalogs } from "../catalog/store";
import { now } from "../model";
import { read, write } from "../prefs";
import { useStore } from "../store";
import { loadArchive, openArchive, outgoing, type Loaded } from "../transfer";
import { ask, busy, FileButton, toast, working } from "../ui";

const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

export function More() {
  const state = useStore();
  const pending = outgoing();
  const works = pending.cards.filter((c) => c.kind === "artwork").length;
  const something = pending.visits.length + pending.cards.length + pending.photos.length > 0;
  const [sent, setSent] = useState(() => read("lastSent", ""));
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [space, setSpace] = useState("");

  useEffect(() => {
    void navigator.storage?.estimate?.().then(({ usage }) => {
      if (usage === undefined) return;
      const mb = Math.round(usage / 1048576);
      setSpace(mb < 1 ? "meno di 1 MB" : `${mb.toLocaleString("it-IT")} MB`);
    });
  }, [state.photos.size]);

  async function send(action: "share" | "save") {
    const started = now();
    const delivered = () => {
      write("lastSent", started);
      setSent(started);
    };
    const message = await working("Preparo l'archivio per il PC…", () => sendArchive(action, delivered));
    if (message) toast(message);
  }

  async function load(files: File[]) {
    setLoaded(null);
    const opened = await working("Controllo il file…", () => openArchive(files[0]));
    if (!opened) return;
    const yes = await ask({
      title: "Caricare questo archivio?",
      message: `Contiene ${count(opened.cards, "scheda", "schede")}, ${count(opened.visits, "visita", "visite")} e ${count(opened.photos, "foto", "foto")}. Si uniscono a ciò che hai sul telefono e possono aggiornare i dati che hai già.`,
      confirm: "Carica",
    });
    if (!yes) return;
    const result = await working("Carico l'archivio…", () => loadArchive(opened, busy));
    if (result) setLoaded(result);
  }

  const artworks = [...state.cards.values()].filter((c) => c.kind === "artwork").length;

  return (
    <>
      <header className="page-title">
        <h1>Altro</h1>
      </header>
      <main>
        <section>
          <h2>Porta le visite sul PC</h2>
          {something ? (
            <>
              <p>
                L'archivio conterrà {count(pending.visits.length, "visita", "visite")},{" "}
                {count(works, "opera", "opere")} e {count(pending.photos.length, "foto", "foto")}.
              </p>
              <div className="stack">
                {inApp() ? (
                  <>
                    <button type="button" className="btn primary big" onClick={() => send("share")}>
                      <Share2 size={22} aria-hidden /> Condividi l'archivio
                    </button>
                    <button type="button" className="btn secondary" onClick={() => send("save")}>
                      <Save size={20} aria-hidden /> Salva sul telefono
                    </button>
                  </>
                ) : (
                  <button type="button" className="btn primary big" onClick={() => send("save")}>
                    <Download size={22} aria-hidden /> Scarica l'archivio
                  </button>
                )}
              </div>
            </>
          ) : (
            <p>Per ora non c'è niente di nuovo da portare sul PC.</p>
          )}
          <p className="hint">
            Con «Condividi» puoi metterlo su Dropbox o Drive, oppure mandartelo per posta. Poi sul PC apri ARTESIA, vai in
            Impostazioni e scegli «Importa dal telefono o da un'esportazione». Il PC aggiunge le novità e non cancella
            niente.
          </p>
          {sent ? (
            <p className="hint">
              Ultimo invio: {new Date(sent).toLocaleString("it-IT", { dateStyle: "long", timeStyle: "short" })}.
            </p>
          ) : null}
        </section>

        <section>
          <h2>Carica l'archivio del PC</h2>
          <p>
            Sul PC, in Impostazioni, premi «Archivio per il telefono», poi porta il file sul telefono e sceglilo qui: avrai
            con te opere, schede e foto, anche senza rete.
          </p>
          <FileButton accept=".zip,.json,application/zip,application/json" onFiles={load}>
            <FolderInput size={20} aria-hidden /> Scegli il file
          </FileButton>
          {loaded ? (
            <p className="notice">
              Fatto: {count(loaded.cards, "scheda", "schede")}, {count(loaded.visits, "visita", "visite")} e{" "}
              {count(loaded.photos, "foto nuova", "foto nuove")}.
              {loaded.unreadable
                ? ` ${count(loaded.unreadable, "foto non si legge ed è rimasta fuori", "foto non si leggono e sono rimaste fuori")}.`
                : ""}
            </p>
          ) : null}
        </section>

        <Downloaded />

        <section>
          <h2>Nel telefono</h2>
          <p>
            {count(state.visits.size, "visita", "visite")}, {count(artworks, "opera", "opere")},{" "}
            {count(state.photos.size, "foto", "foto")}
            {space ? `, ${space} occupati` : ""}.
          </p>
          <p className="hint">
            Visite, appunti e foto restano nel telefono finché non li mandi tu. L'app usa internet solo per scaricare i
            cataloghi delle opere. Se disinstalli l'app, ciò che non hai portato sul PC va perso.
          </p>
          <p className="hint">ARTESIA per il telefono, versione {window.ArtesiaAndroid?.version() ?? "di prova"}.</p>
        </section>
      </main>
    </>
  );
}

/** I cataloghi per il riconoscimento, per poterli togliere quando non servono più. */
function Downloaded() {
  const catalogs = useCatalogs();
  if (!catalogs.museums.size) return null;
  return (
    <section>
      <h2>Cataloghi per il riconoscimento</h2>
      <ul className="rows">
        {[...catalogs.museums.values()].map((museum) => (
          <li key={museum.qid} className="catalog-row">
            <span>
              {museum.label}
              <small>{count(museum.ready, "opera", "opere")}</small>
            </span>
            <button
              type="button"
              className="btn danger"
              onClick={async () => {
                const yes = await ask({
                  title: "Eliminare il catalogo?",
                  message: `${museum.label}. Le tue opere e le tue foto restano.`,
                  confirm: "Elimina",
                  danger: true,
                });
                if (yes) await working("Elimino il catalogo…", () => removeCatalog(museum.qid));
              }}
            >
              Elimina
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
