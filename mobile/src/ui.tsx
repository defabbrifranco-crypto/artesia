/* Componenti usati da più schermate. */
import {
  ArrowLeft,
  BookOpen,
  Ellipsis,
  Frame,
  Heart,
  Search,
  Star,
  X,
} from "lucide-react";
import {
  Component,
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { db } from "./db";
import { nameKey, type Photo } from "./model";

/* ---------- pagina che non si disegna ---------- */

/** Se un dato inatteso blocca una pagina, restano i pulsanti per andare altrove. */
export class Guard extends Component<{ children: ReactNode }, { broken: boolean }> {
  state = { broken: false };
  static getDerivedStateFromError() {
    return { broken: true };
  }
  componentDidCatch(error: unknown) {
    console.error(error);
  }
  render() {
    if (!this.state.broken) return this.props.children;
    return (
      <main>
        <p>Questa pagina non si riesce a mostrare. I tuoi dati non sono stati cancellati.</p>
        <p>
          <Link className="btn secondary" to="/altro">
            Vai ad «Altro»
          </Link>
        </p>
        <p>
          <Link className="btn quiet" to="/opere">
            Vai alle opere
          </Link>
        </p>
      </main>
    );
  }
}

/* ---------- immagini ---------- */

export function useImageUrl(store: "thumbs" | "large", uid: string | undefined): string {
  const [image, setImage] = useState({ uid: "", url: "" });
  useEffect(() => {
    if (!uid) return;
    let url = "";
    let gone = false;
    db()
      .then((base) => base.get(store, uid))
      .then((record) => {
        if (record && !gone) {
          url = URL.createObjectURL(record.blob);
          setImage({ uid, url });
        }
      })
      .catch(console.error);
    return () => {
      gone = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [store, uid]);
  return image.uid === uid ? image.url : "";
}

/** Un'opera appesa: cornice dorata, immagine intera, mai ritagliata. */
export function Framed({ photo, alt = "" }: { photo?: Photo; alt?: string }) {
  const url = useImageUrl("thumbs", photo?.uid);
  return (
    <span className="canvas">
      {!photo ? <span className="noimage">senza foto</span> : url ? <img src={url} alt={alt} /> : null}
    </span>
  );
}

export function Hung({ to, photo, title, sub, work = true }: {
  to: string;
  photo?: Photo;
  title: string;
  sub?: string;
  work?: boolean;
}) {
  return (
    <li className="hung">
      <Link to={to}>
        <Framed photo={photo} />
        <span className="tag">
          <span className={work ? "tag-title work" : "tag-title"}>{title}</span>
          {sub ? <span className="tag-sub">{sub}</span> : null}
        </span>
      </Link>
    </li>
  );
}

/* ---------- struttura ---------- */

export function useGoBack(fallback = "/") {
  const navigate = useNavigate();
  return useCallback(() => {
    if ((window.history.state as { idx?: number } | null)?.idx) navigate(-1);
    else navigate(fallback, { replace: true });
  }, [navigate, fallback]);
}

export function BackButton({ fallback }: { fallback?: string }) {
  const back = useGoBack(fallback);
  return (
    <button type="button" className="icon back" onClick={back} aria-label="Indietro">
      <ArrowLeft size={24} />
    </button>
  );
}

export function TopBar({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <header className="topbar">
      <BackButton />
      <h1>{title}</h1>
      {children}
    </header>
  );
}

export function Tabs() {
  const tabs = [
    { to: "/", label: "Visite", Icon: BookOpen },
    { to: "/opere", label: "Opere", Icon: Frame },
    { to: "/cerca", label: "Cerca", Icon: Search },
    { to: "/altro", label: "Altro", Icon: Ellipsis },
  ];
  return (
    <nav className="tabs">
      {tabs.map(({ to, label, Icon }) => (
        <NavLink key={to} to={to} end replace>
          <Icon size={24} aria-hidden />
          {label}
        </NavLink>
      ))}
    </nav>
  );
}

/* ---------- comandi ---------- */

/** Un pulsante che apre la fotocamera o la galleria. */
export function FileButton({ children, accept = "image/*", capture, multiple, className = "btn secondary", onFiles }: {
  children: ReactNode;
  accept?: string;
  capture?: boolean;
  multiple?: boolean;
  className?: string;
  onFiles: (files: File[]) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <button type="button" className={className} onClick={() => input.current?.click()}>
        {children}
      </button>
      <input
        ref={input}
        type="file"
        hidden
        accept={accept}
        capture={capture ? "environment" : undefined}
        multiple={multiple}
        onChange={(event) => {
          const files = [...(event.target.files ?? [])];
          event.target.value = "";
          if (files.length) onFiles(files);
        }}
      />
    </>
  );
}

export function Stars({ value, onChange }: { value: number | null; onChange: (value: number | null) => void }) {
  return (
    <span className="stars" role="group" aria-label="Voto">
      {[1, 2, 3, 4, 5].map((n) => (
        <button
          key={n}
          type="button"
          className="icon"
          aria-label={`${n} su 5`}
          aria-pressed={value === n}
          onClick={() => onChange(value === n ? null : n)}
        >
          <Star size={28} fill={value && n <= value ? "currentColor" : "none"} />
        </button>
      ))}
    </span>
  );
}

export function Favorite({ value, onChange }: { value: boolean; onChange: (value: boolean) => void }) {
  return (
    <button type="button" className="btn quiet favorite" aria-pressed={value} onClick={() => onChange(!value)}>
      <Heart size={22} fill={value ? "currentColor" : "none"} />
      {value ? "Fra le preferite" : "Preferita"}
    </button>
  );
}

export interface Option {
  id: string;
  label: string;
  detail?: string;
}

/** Campo di testo con i suggerimenti sotto, scelti con il dito. */
export function Suggest({ label, value, onChange, options, onPick, placeholder, autoFocus, capitalize = "sentences" }: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: Option[];
  onPick?: (option: Option) => void;
  placeholder?: string;
  autoFocus?: boolean;
  capitalize?: "words" | "sentences";
}) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const key = nameKey(value);
  const found = open && key
    ? options.filter((o) => nameKey(o.label).includes(key)).slice(0, 6)
    : [];
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        value={value}
        placeholder={placeholder}
        autoFocus={autoFocus}
        autoComplete="off"
        autoCapitalize={capitalize}
        onChange={(e) => {
          onChange(e.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
      />
      {found.length > 0 && !(found.length === 1 && found[0].label === value) ? (
        <ul className="suggestions">
          {found.map((option) => (
            <li key={option.id}>
              <button
                type="button"
                onClick={() => {
                  onChange(option.label);
                  onPick?.(option);
                  setOpen(false);
                }}
              >
                <span>{option.label}</span>
                {option.detail ? <small>{option.detail}</small> : null}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

/** Area di testo che si salva da sola: nessun pulsante da ricordare al museo. */
export function AutoText({ label, value, onSave, placeholder, rows = 4 }: {
  label: string;
  value: string;
  onSave: (value: string) => void;
  placeholder?: string;
  rows?: number;
}) {
  const id = useId();
  const [draft, setDraft] = useState(value);
  const saved = useRef(value);
  const latest = useRef(value);
  const save = useRef(onSave);
  save.current = onSave;

  const flush = useCallback(() => {
    if (latest.current !== saved.current) {
      saved.current = latest.current;
      save.current(latest.current);
    }
  }, []);

  useEffect(() => {
    // il valore è cambiato da fuori (per esempio caricando l'archivio del PC)
    if (value !== saved.current) {
      saved.current = latest.current = value;
      setDraft(value);
    }
  }, [value]);

  useEffect(() => {
    const timer = setTimeout(flush, 600);
    return () => clearTimeout(timer);
  }, [draft, flush]);

  useEffect(() => {
    document.addEventListener("visibilitychange", flush);
    window.addEventListener("pagehide", flush);
    return () => {
      document.removeEventListener("visibilitychange", flush);
      window.removeEventListener("pagehide", flush);
      flush();
    };
  }, [flush]);

  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <textarea
        id={id}
        rows={rows}
        value={draft}
        placeholder={placeholder}
        onChange={(e) => {
          latest.current = e.target.value;
          setDraft(e.target.value);
        }}
        onBlur={flush}
      />
    </div>
  );
}

/* ---------- finestre, avvisi, attese ---------- */

interface Question {
  title: string;
  message?: string;
  confirm: string;
  danger?: boolean;
  answer: (yes: boolean) => void;
}

interface Layer {
  question: Question | null;
  notice: string;
  busy: string;
}

let layer: Layer = { question: null, notice: "", busy: "" };
const watchers = new Set<() => void>();
let noticeTimer: ReturnType<typeof setTimeout> | undefined;

function show(patch: Partial<Layer>) {
  layer = { ...layer, ...patch };
  watchers.forEach((watch) => watch());
}

export const ask = (question: Omit<Question, "answer">): Promise<boolean> =>
  new Promise((resolve) =>
    show({
      question: {
        ...question,
        answer: (yes) => {
          show({ question: null });
          resolve(yes);
        },
      },
    }),
  );

export function toast(notice: string) {
  clearTimeout(noticeTimer);
  show({ notice });
  noticeTimer = setTimeout(() => show({ notice: "" }), 4500);
}

export const busy = (message: string) => show({ busy: message });

/** Esegue un lavoro lungo mostrando che cosa succede; gli errori diventano avvisi. */
export async function working<T>(message: string, job: () => Promise<T>): Promise<T | undefined> {
  busy(message);
  try {
    return await job();
  } catch (error) {
    console.error(error);
    const full = error instanceof DOMException && error.name === "QuotaExceededError";
    toast(full ? "Memoria del telefono piena: libera spazio e riprova." : error instanceof Error ? error.message : "Qualcosa è andato storto.");
    return undefined;
  } finally {
    busy("");
  }
}

/* Le finestre aperte, per chiuderle con il tasto «indietro» del telefono. */
const open: (() => void)[] = [];

export function useOverlay(active: boolean, close: () => void) {
  useEffect(() => {
    if (!active) return;
    open.push(close);
    return () => {
      const at = open.lastIndexOf(close);
      if (at >= 0) open.splice(at, 1);
    };
  }, [active, close]);
}

export function closeTopOverlay(): boolean {
  if (layer.question) {
    layer.question.answer(false);
    return true;
  }
  if (layer.busy) return true;
  const top = open.at(-1);
  top?.();
  return Boolean(top);
}

export function Layers() {
  const state = useSyncExternalStore(
    (watch) => {
      watchers.add(watch);
      return () => watchers.delete(watch);
    },
    () => layer,
  );
  const { question } = state;
  return (
    <>
      {question ? (
        <div className="shade" onClick={() => question.answer(false)}>
          <div className="dialog" role="alertdialog" aria-modal="true" aria-label={question.title} onClick={(e) => e.stopPropagation()}>
            <h2>{question.title}</h2>
            {question.message ? <p>{question.message}</p> : null}
            <div className="actions end">
              <button type="button" className="btn quiet" onClick={() => question.answer(false)}>
                Annulla
              </button>
              <button
                type="button"
                className={question.danger ? "btn destructive" : "btn primary"}
                onClick={() => question.answer(true)}
              >
                {question.confirm}
              </button>
            </div>
          </div>
        </div>
      ) : null}
      {state.busy ? (
        <div className="shade">
          <div className="dialog waiting" role="status">
            <span className="spinner" aria-hidden />
            {state.busy}
          </div>
        </div>
      ) : null}
      <div className="toast-area" aria-live="polite">
        {state.notice ? <p className="toast">{state.notice}</p> : null}
      </div>
    </>
  );
}

/** La foto a tutto schermo; si chiude con la croce o con «indietro». */
export function Viewer({ photo, onClose, children }: { photo: Photo; onClose: () => void; children?: ReactNode }) {
  const url = useImageUrl("large", photo.uid);
  const [zoom, setZoom] = useState(false);
  useOverlay(true, onClose);
  return (
    <div className="viewer" role="dialog" aria-modal="true" aria-label="Foto">
      <button type="button" className="icon close" onClick={onClose} aria-label="Chiudi">
        <X size={28} />
      </button>
      <div className={zoom ? "viewer-image zoom" : "viewer-image"}>
        {url ? <img src={url} alt={photo.caption ?? ""} onClick={() => setZoom(!zoom)} /> : null}
      </div>
      {photo.caption ? <p className="caption">{photo.caption}</p> : null}
      {children ? <div className="viewer-actions">{children}</div> : null}
    </div>
  );
}

export function Thumb({ photo, onClick }: { photo: Photo; onClick: () => void }) {
  const url = useImageUrl("thumbs", photo.uid);
  return (
    <button type="button" className="thumb" onClick={onClick} aria-label={photo.caption || "Apri la foto"}>
      {url ? <img src={url} alt="" /> : null}
    </button>
  );
}
