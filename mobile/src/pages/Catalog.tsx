/* Il catalogo di un museo: sceglierlo su Wikidata, scaricarlo, aggiornarlo, toglierlo. */
import { Search, Trash2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { catalogOf, isComplete, removeCatalog, startDownload, stopDownload, useCatalogs } from "../catalog/store";
import { findMuseums, MAX_WORKS, type MuseumHit } from "../catalog/wikimedia";
import { useStore } from "../store";
import { ask, TopBar, working } from "../ui";
import { Missing } from "./Missing";
import { DownloadProgress } from "./Recognition";

/** spazio per opera: miniatura e punti di confronto */
const MB_PER_WORK = 0.06;

export function CatalogPage() {
  const { uid = "" } = useParams();
  const state = useStore();
  const catalogs = useCatalogs();
  const visit = state.visits.get(uid);
  if (!visit) return <Missing what="Questa visita non c'è più." />;

  const card = visit.museum_uid ?? visit.uid;
  const museum = catalogOf(catalogs, card);
  const job = museum && catalogs.job?.qid === museum.qid ? catalogs.job : null;
  const complete = museum ? isComplete(museum) : false;

  return (
    <>
      <TopBar title="Catalogo delle opere" />
      <main>
        {!catalogs.ready ? (
          <p className="loading">Un momento…</p>
        ) : museum ? (
          <>
            <section>
              <h2>{museum.label}</h2>
              {job ? (
                <>
                  <DownloadProgress job={job} />
                  <p className="hint">Puoi tornare alla visita: lo scaricamento continua finché l'app resta aperta.</p>
                  <button type="button" className="btn secondary" onClick={() => void stopDownload()}>
                    Interrompi
                  </button>
                </>
              ) : complete ? (
                <>
                  <p>
                    {museum.ready} opere pronte. Fotografa un quadro dalla visita e ti propongo quale è.
                    {museum.skipped ? ` Immagini che non si sono potute scaricare: ${museum.skipped}.` : ""}
                  </p>
                  {/* un aggiornamento non riuscito lascia il catalogo com'era, ma va detto */}
                  {catalogs.stopped.has(museum.qid) ? <p>{catalogs.stopped.get(museum.qid)}</p> : null}
                </>
              ) : (
                <>
                  <p>
                    {museum.total ? `${museum.ready} opere scaricate su ${museum.total}.` : "Non ancora scaricato."}{" "}
                    {catalogs.stopped.get(museum.qid)}
                  </p>
                  <button type="button" className="btn primary" onClick={() => void startDownload(card, museum.qid, museum.label)}>
                    Riprendi lo scaricamento
                  </button>
                </>
              )}
              {job ? null : (
                <div className="actions">
                  <button type="button" className="btn quiet" onClick={() => void startDownload(card, museum.qid, museum.label, true)}>
                    Cerca opere nuove
                  </button>
                  <button
                    type="button"
                    className="btn danger"
                    onClick={async () => {
                      const yes = await ask({
                        title: "Eliminare il catalogo?",
                        message: "Si liberano le immagini di confronto. Le tue opere e le tue foto restano.",
                        confirm: "Elimina",
                        danger: true,
                      });
                      if (yes) await working("Elimino il catalogo…", () => removeCatalog(museum.qid));
                    }}
                  >
                    <Trash2 size={20} aria-hidden /> Elimina il catalogo
                  </button>
                </div>
              )}
              <p className="hint">Dati da Wikidata, immagini da Wikimedia Commons, ognuna con la sua licenza.</p>
            </section>
            <details>
              <summary>Non è il museo giusto?</summary>
              <FindMuseum card={card} name={visit.museum_name} />
            </details>
          </>
        ) : (
          <section>
            <h2>Quale museo è?</h2>
            <p>
              Scegli il museo per scaricare le immagini delle sue opere. Si fa una volta sola, meglio con il Wi-Fi; poi il
              riconoscimento funziona anche senza rete.
            </p>
            <FindMuseum card={card} name={visit.museum_name} />
          </section>
        )}
      </main>
    </>
  );
}

type Found = { searching: boolean; hits?: MuseumHit[]; error?: string };

function FindMuseum({ card, name }: { card: string; name: string }) {
  const [query, setQuery] = useState(name);
  const [found, setFound] = useState<Found>({ searching: false });
  const request = useRef<AbortController>(null);

  const look = useCallback(async (words: string) => {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setFound({ searching: true });
    try {
      const hits = await findMuseums(words.trim(), controller.signal);
      if (!controller.signal.aborted) setFound({ searching: false, hits });
    } catch (error) {
      console.error(error);
      if (!controller.signal.aborted) {
        setFound({ searching: false, error: error instanceof Error ? error.message : "La ricerca non è riuscita." });
      }
    }
  }, []);

  useEffect(() => () => request.current?.abort(), []);

  async function choose(hit: MuseumHit) {
    const works = Math.min(hit.works, MAX_WORKS);
    const size = Math.max(1, Math.round(works * MB_PER_WORK));
    const which = hit.works > MAX_WORKS ? `le ${MAX_WORKS} opere più note` : works === 1 ? "1 opera" : `${works} opere`;
    const yes = await ask({
      title: "Scaricare il catalogo?",
      message: `${hit.label}: ${which}, circa ${size} MB. Meglio con il Wi-Fi.`,
      confirm: "Scarica",
    });
    if (yes) void startDownload(card, hit.qid, hit.label);
  }

  return (
    <>
      <form
        className="find"
        onSubmit={(event) => {
          event.preventDefault();
          if (query.trim()) void look(query);
        }}
      >
        <label className="field">
          <span>Nome del museo, chiesa o palazzo</span>
          <input value={query} onChange={(e) => setQuery(e.target.value)} autoCapitalize="words" />
        </label>
        <button type="submit" className="btn secondary" disabled={!query.trim() || found.searching}>
          <Search size={20} aria-hidden /> Cerca su Wikidata
        </button>
      </form>
      <p className="hint">
        In rete vanno solo il nome scritto qui e le richieste delle immagini, a Wikidata e Wikimedia Commons. Le tue foto,
        le visite e gli appunti non escono dal telefono.
      </p>
      <div aria-live="polite">
        {found.searching ? (
          <p className="searching">
            <span className="spinner" aria-hidden /> Cerco su Wikidata…
          </p>
        ) : found.error ? (
          <p>{found.error}</p>
        ) : found.hits && !found.hits.length ? (
          <p>
            Con questo nome non trovo opere con un'immagine. Prova il nome più conosciuto, per esempio «Uffizi»; il catalogo
            libero però non copre tutti i musei.
          </p>
        ) : null}
        {found.hits?.length ? (
          <ul className="hits">
            {found.hits.map((hit) => (
              <li key={hit.qid}>
                <button type="button" onClick={() => void choose(hit)}>
                  <strong>{hit.label}</strong>
                  {hit.description ? <span>{hit.description}</span> : null}
                  <small>{hit.works === 1 ? "1 opera" : `${hit.works.toLocaleString("it-IT")} opere`} con immagine</small>
                </button>
              </li>
            ))}
          </ul>
        ) : null}
      </div>
    </>
  );
}
