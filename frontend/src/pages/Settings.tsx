// Impostazioni: aspetto, password, backup, esportazione, manutenzione.
import { Download, Upload } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useAction, useGet } from "../api/hooks";
import type { AuthState, Backup, ImportReport, ModuleStatus, SystemInfo } from "../api/types";
import { useConfirm, useToast } from "../components/feedback";
import { ErrorBox, Field, Loading } from "../components/ui";
import { formatBytes, formatDate } from "../format";
import { savedTheme, saveTheme } from "../theme";

export default function Settings() {
  return (
    <div className="column">
      <h1>Impostazioni</h1>
      <p className="phone-only">
        <Link to="/fonti">Le fonti dell'archivio</Link>
      </p>
      <Appearance />
      <Access />
      <Backups />
      <Transfer />
      <Maintenance />
      <Modules />
      <Info />
    </div>
  );
}

function Appearance() {
  const [theme, setTheme] = useState(savedTheme);
  return (
    <section>
      <h2>Aspetto</h2>
      <Field label="Tema">
        <select
          value={theme}
          onChange={(e) => {
            setTheme(e.target.value);
            saveTheme(e.target.value);
          }}
        >
          <option value="">Come il dispositivo</option>
          <option value="light">Chiaro</option>
          <option value="dark">Scuro</option>
        </select>
      </Field>
    </section>
  );
}

function Access() {
  const auth = useGet<AuthState>("/api/auth/state");
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const required = auth.data?.required ?? false;
  const mismatch = again !== "" && next !== again;

  const change = useAction(
    () => api.post("/api/auth/password", { current_password: required ? current : null, new_password: next }),
    {
      done: "Password salvata",
      onDone: () => {
        setCurrent("");
        setNext("");
        setAgain("");
      },
    },
  );
  const logout = useAction(
    async () => {
      await api.post("/api/auth/logout");
      // su un dispositivo condiviso non devono restare copie delle schede
      if ("caches" in window) await Promise.all((await caches.keys()).map((key) => caches.delete(key)));
    },
    { onDone: () => window.location.assign("/") },
  );
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (next === again) change.mutate();
  };

  return (
    <section>
      <h2>Password e accesso dal telefono</h2>
      <p>
        {required
          ? "La password è attiva: viene chiesta a chiunque apra ARTESIA."
          : "Non c'è una password. Serve solo se vuoi aprire ARTESIA dal telefono."}
      </p>
      <form onSubmit={submit}>
        {required && (
          <Field label="Password attuale">
            <input type="password" autoComplete="current-password" required value={current}
              onChange={(e) => setCurrent(e.target.value)} />
          </Field>
        )}
        <Field label={required ? "Nuova password" : "Password"} hint="Almeno 8 caratteri">
          <input type="password" autoComplete="new-password" required minLength={8} value={next}
            onChange={(e) => setNext(e.target.value)} />
        </Field>
        <Field label="Ripeti la password" error={mismatch ? "Le due password non coincidono" : undefined}>
          <input type="password" autoComplete="new-password" required value={again}
            onChange={(e) => setAgain(e.target.value)} />
        </Field>
        <div className="actions">
          <button className="btn secondary" disabled={change.isPending || mismatch}>
            {required ? "Cambia password" : "Imposta password"}
          </button>
          {required && (
            <button type="button" className="btn quiet" onClick={() => logout.mutate()}>
              Esci
            </button>
          )}
        </div>
      </form>
      <h3>Aprire ARTESIA dal telefono</h3>
      <ol className="steps">
        <li>Sul PC chiudi la finestra di ARTESIA, poi fai doppio clic su «Avvia ARTESIA per il telefono».</li>
        <li>Collega il telefono alla stessa rete Wi-Fi del PC.</li>
        <li>Nel browser del telefono scrivi l'indirizzo che compare nella finestra sul PC.</li>
      </ol>
      <p className="muted">
        Sulla rete di casa il collegamento non è cifrato: non usarlo su reti pubbliche, per esempio di bar o alberghi.
      </p>
    </section>
  );
}

function Backups() {
  const backups = useGet<{ items: Backup[] }>("/api/system/backups");
  const confirm = useConfirm();
  const input = useRef<HTMLInputElement>(null);
  const create = useAction(() => api.post("/api/system/backup"), { done: "Backup creato" });
  const restore = useAction(
    (source: string | File) => {
      if (typeof source === "string") return api.post(`/api/system/backups/${source}/restore`);
      const form = new FormData();
      form.set("file", source);
      return api.post("/api/system/restore", form);
    },
    { done: "Backup ripristinato" },
  );
  const ask = async (source: string | File) => {
    const yes = await confirm({
      title: "Ripristinare questo backup?",
      text: "Schede, foto e diario di adesso vengono sostituiti da quelli del backup. Prima ARTESIA salva una copia dello stato attuale.",
      action: "Ripristina",
      danger: true,
    });
    if (yes) restore.mutate(source);
  };

  return (
    <section>
      <h2>Backup</h2>
      <p>
        Un backup è un unico file con tutto: schede, foto e diario. Ogni tanto scaricane uno e conservalo fuori dal
        computer, per esempio su una chiavetta.
      </p>
      <div className="actions">
        <button type="button" className="btn primary" disabled={create.isPending} onClick={() => create.mutate()}>
          {create.isPending ? "Creo il backup…" : "Crea un backup"}
        </button>
        <button type="button" className="btn secondary" disabled={restore.isPending} onClick={() => input.current?.click()}>
          <Upload size={16} /> {restore.isPending ? "Ripristino…" : "Ripristina da un file"}
        </button>
        <input
          ref={input}
          type="file"
          accept=".zip,application/zip"
          hidden
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (file) ask(file);
          }}
        />
      </div>
      {backups.isError && <ErrorBox error={backups.error} />}
      <ul className="plain">
        {backups.data?.items.map((b) => (
          <li key={b.name} className="backup">
            <span>
              {formatDate(b.created_at)}, {new Date(b.created_at).toLocaleTimeString("it-IT", { timeStyle: "short" })}
              <small className="muted">{formatBytes(b.size_bytes)}</small>
            </span>
            <span className="actions">
              <a className="btn quiet" href={`/api/system/backups/${b.name}`} download>
                <Download size={16} /> Scarica
              </a>
              <button type="button" className="btn quiet" disabled={restore.isPending} onClick={() => ask(b.name)}>
                Ripristina
              </button>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

const SECTION_NAMES: Record<string, string> = {
  sources: "fonti",
  entities: "schede",
  relations: "collegamenti",
  collections: "collezioni",
  collection_items: "voci nelle collezioni",
  visits: "visite",
  visit_items: "opere nelle visite",
  photos: "foto",
  notes: "appunti",
};
const counts = (group: Record<string, number>) =>
  Object.entries(group)
    .map(([key, n]) => `${SECTION_NAMES[key] ?? key} ${n}`)
    .join(", ") || "nulla";

function Transfer() {
  const toast = useToast();
  const [file, setFile] = useState<File | null>(null);
  const [report, setReport] = useState<ImportReport | null>(null);
  const run = useAction(
    ({ data, dryRun }: { data: File; dryRun: boolean }) => {
      const form = new FormData();
      form.set("file", data);
      form.set("dry_run", String(dryRun));
      return api.post<ImportReport>("/api/system/import", form);
    },
    {
      onDone: (result) => {
        setReport(result);
        if (!result.dry_run) toast("Importazione completata");
      },
    },
  );

  return (
    <section>
      <h2>Esporta e importa i dati</h2>
      <p>
        L'archivio per il telefono contiene schede, visite e foto ridotte: aprilo dall'app, alla voce Altro. Il file JSON
        contiene solo le informazioni, senza foto. Per una copia completa usa il backup.
      </p>
      <div className="actions">
        <a className="btn secondary" href="/api/system/export?photos=true" download>
          <Download size={16} /> Archivio per il telefono
        </a>
        <a className="btn secondary" href="/api/system/export" download>
          <Download size={16} /> Solo dati (JSON)
        </a>
      </div>
      <Field label="Importa dal telefono o da un'esportazione" hint="Prima viene fatta una prova che non scrive nulla">
        <input
          type="file"
          accept=".json,.zip,application/json,application/zip"
          onChange={(e) => {
            const chosen = e.target.files?.[0] ?? null;
            setFile(chosen);
            setReport(null);
            if (chosen) run.mutate({ data: chosen, dryRun: true });
          }}
        />
      </Field>
      {report && (
        <div className="report" role="status">
          <p>
            <strong>{report.dry_run ? "Esito della prova: non è stato scritto nulla." : "Importazione eseguita."}</strong>
          </p>
          <p>{report.dry_run ? "Da aggiungere" : "Aggiunto"}: {counts(report.created)}</p>
          <p>{report.dry_run ? "Da aggiornare" : "Aggiornato"}: {counts(report.updated)}</p>
          {Object.keys(report.skipped).length > 0 && <p>Già presente, saltato: {counts(report.skipped)}</p>}
          {[...report.errors.map((e) => e.message), ...report.warnings.map((w) => w.message)].map((message, i) => (
            <p key={i} className="errorbox">
              {message}
            </p>
          ))}
          {report.dry_run && file && (
            <button type="button" className="btn primary" disabled={run.isPending}
              onClick={() => run.mutate({ data: file, dryRun: false })}>
              Importa davvero
            </button>
          )}
        </div>
      )}
    </section>
  );
}

function Maintenance() {
  const toast = useToast();
  const reindex = useAction(() => api.post("/api/system/reindex"), { done: "Indice di ricerca ricostruito" });
  const clear = useAction(() => api.del<{ removed: number }>("/api/system/tmp"), {
    onDone: (r) => toast(`File temporanei rimossi: ${r.removed}`),
  });
  return (
    <section>
      <h2>Manutenzione</h2>
      <p className="muted">Servono di rado: se la ricerca non trova una voce che c'è, ricostruisci l'indice.</p>
      <div className="actions">
        <button type="button" className="btn secondary" disabled={reindex.isPending} onClick={() => reindex.mutate()}>
          Ricostruisci l'indice di ricerca
        </button>
        <button type="button" className="btn secondary" disabled={clear.isPending} onClick={() => clear.mutate()}>
          Svuota i file temporanei
        </button>
      </div>
    </section>
  );
}

function Modules() {
  const modules = useGet<{ modules: ModuleStatus[] }>("/api/modules");
  return (
    <section>
      <h2>Funzioni non ancora attive</h2>
      <p className="muted">Sono previste nelle fasi successive del progetto. Per ora non fanno nulla.</p>
      <ul className="plain">
        {modules.data?.modules.map((m) => (
          <li key={m.name} className="module">
            <strong>{m.label}</strong>
            <p>{m.description}</p>
            <small className="muted">{m.available ? "Attiva" : m.reason}</small>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Info() {
  const info = useGet<SystemInfo>("/api/system/info");
  if (!info.data) return info.isError ? <ErrorBox error={info.error} /> : <Loading />;
  const { version, database, photos } = info.data;
  return (
    <section>
      <h2>Informazioni</h2>
      <dl className="facts">
        <div>
          <dt>Versione</dt>
          <dd>{version}</dd>
        </div>
        <div>
          <dt>Archivio</dt>
          <dd className="path">
            {database.path}, {formatBytes(database.size_bytes)}
          </dd>
        </div>
        <div>
          <dt>Foto</dt>
          <dd>
            {photos.count}, {formatBytes(photos.size_bytes)}
          </dd>
        </div>
      </dl>
      <Link to="/impostazioni/api">Pagina tecnica: le API di ARTESIA</Link>
    </section>
  );
}
