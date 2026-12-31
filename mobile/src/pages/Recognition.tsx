/*
 * Il riconoscimento dentro le schermate: che cosa propone per una foto, lo stato del catalogo
 * nella pagina della visita e il rimando a Google Lens. L'app propone, decide chi guarda.
 */
import { ScanSearch, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { inApp, lookUp } from "../android";
import { catalogDb, type Work } from "../catalog/db";
import { catalogOf, isComplete, startDownload, useCatalogs, type Job } from "../catalog/store";
import { db } from "../db";
import { recognize, type Recognition } from "../recognize/engine";
import { ask, toast, working } from "../ui";

/** L'immagine di confronto, presa dal catalogo scaricato. */
function useCatalogImage(key: string | undefined): string {
  const [image, setImage] = useState({ key: "", url: "" });
  useEffect(() => {
    if (!key) return;
    let url = "";
    let gone = false;
    catalogDb()
      .then((base) => base.get("thumbs", key))
      .then((record) => {
        if (record && !gone) {
          url = URL.createObjectURL(record.blob);
          setImage({ key, url });
        }
      })
      .catch(console.error);
    return () => {
      gone = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [key]);
  return image.key === key ? image.url : "";
}

/** Cerca la foto `photo` nel catalogo `qid` e propone l'opera, da confermare. */
export function Recognize({ qid, photo, onAccept }: { qid: string; photo: string; onAccept: (work: Work) => void }) {
  const [attempt, setAttempt] = useState(0);
  const [skipped, setSkipped] = useState(0);
  const [search, setSearch] = useState<{ progress: number; found?: Recognition; error?: string }>({ progress: 0 });

  useEffect(() => {
    let gone = false;
    setSearch({ progress: 0 });
    setSkipped(0);
    (async () => {
      const record = await (await db()).get("large", photo);
      if (!record) throw new Error("La foto non c'è più.");
      const found = await recognize(qid, record.blob, (progress) => {
        if (!gone) setSearch({ progress });
      });
      if (!gone) setSearch({ progress: 1, found });
    })().catch((error) => {
      console.error(error);
      if (!gone) setSearch({ progress: 1, error: error instanceof Error ? error.message : "Qualcosa è andato storto." });
    });
    return () => {
      gone = true;
    };
  }, [qid, photo, attempt]);

  const proposal = search.found?.proposals[skipped];
  const image = useCatalogImage(proposal?.work.key);

  return (
    <section className="recognition" aria-label="Riconoscimento" aria-live="polite">
      {search.error ? (
        <>
          <p>{search.error}</p>
          <button type="button" className="btn secondary" onClick={() => setAttempt(attempt + 1)}>
            Riprova
          </button>
        </>
      ) : !search.found ? (
        <>
          <p className="searching">
            <span className="spinner" aria-hidden /> Cerco l'opera nel catalogo del museo…
          </p>
          {search.progress ? <progress value={search.progress} /> : null}
        </>
      ) : proposal ? (
        <>
          <h2>{skipped ? "Allora forse è questa" : "È questa?"}</h2>
          <div className="match">
            <span className="canvas">{image ? <img src={image} alt="" /> : null}</span>
            <div>
              <p className="match-title work">{proposal.work.title || "Senza titolo nel catalogo"}</p>
              {proposal.work.artist ? <p>{proposal.work.artist}</p> : null}
              {proposal.work.date ? <p>{proposal.work.date}</p> : null}
              <p className="hint">Affidabilità {skipped ? "bassa" : search.found.confidence}</p>
            </div>
          </div>
          {/* diverse licenze di Commons chiedono di nominare l'autore accanto all'immagine */}
          <p className="hint">
            {["Immagine di confronto: Wikimedia Commons", proposal.work.license, proposal.work.credit].filter(Boolean).join(", ")}
          </p>
          <div className="actions">
            <button type="button" className="btn primary" onClick={() => onAccept(proposal.work)}>
              Sì, è questa
            </button>
            <button type="button" className="btn quiet" onClick={() => setSkipped(skipped + 1)}>
              No
            </button>
          </div>
        </>
      ) : (
        <p>
          {skipped
            ? "Va bene: scrivi tu il titolo."
            : "Non l'ho riconosciuta. Se è un quadro, inquadralo per intero, al centro e abbastanza grande, di fronte e senza riflessi."}
        </p>
      )}
    </section>
  );
}

/** Solo nell'app: apre la condivisione di Android, da cui scegliere Google Lens. */
export function LensButton({ photo }: { photo: string }) {
  if (!inApp()) return null;
  return (
    <button
      type="button"
      className="btn quiet"
      onClick={async () => {
        const yes = await ask({
          title: "Cercare la foto fuori da ARTESIA?",
          message: "La foto passa all'app che scegli. Con Google Lens viene inviata a Google.",
          confirm: "Scegli l'app",
        });
        if (!yes) return;
        const message = await working("Preparo la foto…", async () => {
          const record = await (await db()).get("large", photo);
          return record ? lookUp(record.blob) : "La foto non c'è più.";
        });
        if (message) toast(message);
      }}
    >
      <Search size={20} aria-hidden /> Cerca con Google Lens
    </button>
  );
}

export function DownloadProgress({ job }: { job: Job }) {
  return (
    <>
      {job.phase === "list" ? (
        <>
          <p>Chiedo a Wikidata l'elenco delle opere. Può volerci qualche minuto.</p>
          <progress />
        </>
      ) : (
        <>
          <p>
            Scarico le immagini: {job.done} di {job.total}.
          </p>
          <progress value={job.done} max={job.total || 1} />
        </>
      )}
      {job.waiting ? (
        <p className="hint">Wikimedia chiede di rallentare: riprendo da solo fra {job.waiting} s.</p>
      ) : null}
    </>
  );
}

/** Nella pagina della visita: se il riconoscimento è pronto e, se no, come attivarlo. */
export function CatalogStatus({ visit, card }: { visit: string; card: string }) {
  const catalogs = useCatalogs();
  if (!catalogs.ready) return null;
  const museum = catalogOf(catalogs, card);
  const page = `/visita/${visit}/catalogo`;

  if (!museum) {
    return (
      <section className="catalog-status">
        <p>Vuoi che l'app riconosca i quadri che fotografi? Scarica una volta il catalogo di questo museo.</p>
        <Link className="btn secondary" to={page}>
          <ScanSearch size={20} aria-hidden /> Attiva il riconoscimento
        </Link>
      </section>
    );
  }
  const job = catalogs.job?.qid === museum.qid ? catalogs.job : null;
  // quando è tutto pronto basta una riga: in sala contano le foto
  if (!job && isComplete(museum)) {
    return (
      <p className="catalog-ready">
        Riconoscimento pronto: {museum.ready} opere nel catalogo. <Link to={page}>Gestisci il catalogo</Link>
      </p>
    );
  }
  return (
    <section className="catalog-status">
      {job ? (
        <DownloadProgress job={job} />
      ) : (
        <>
          <p>
            {museum.total ? `Catalogo incompleto: ${museum.ready} opere su ${museum.total}.` : "Catalogo non ancora scaricato."}{" "}
            {catalogs.stopped.get(museum.qid)}
          </p>
          <button type="button" className="btn secondary" onClick={() => void startDownload(card, museum.qid, museum.label)}>
            Riprendi lo scaricamento
          </button>
        </>
      )}
      <Link className="btn quiet" to={page}>
        Gestisci il catalogo
      </Link>
    </section>
  );
}
