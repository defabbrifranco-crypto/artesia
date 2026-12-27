// La scheda: l'opera appesa alla parete con il suo cartellino, poi la documentazione.
import { Heart, Pencil, Trash2 } from "lucide-react";
import { useState, type CSSProperties, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, photoUrl } from "../api/client";
import { useAction, useGet, useRegistry } from "../api/hooks";
import type { Collection, DetailField, EntityDetail, EntityPageData, Registry, Visit } from "../api/types";
import { Hung } from "../components/entity";
import { useConfirm } from "../components/feedback";
import { PhotoManager } from "../components/PhotoManager";
import { Assertions, Notes, Relations } from "../components/sections";
import { ErrorBox, Field, Loading, Stars } from "../components/ui";
import { dating, formatDate, today } from "../format";

export default function EntityPage() {
  const id = Number(useParams().id);
  const entity = useGet<EntityDetail>(`/api/entities/${id}`);
  const registry = useRegistry();
  if (entity.isError) return <ErrorBox error={entity.error} />;
  if (!entity.data || !registry.data) return <Loading />;
  return <Sheet key={id} entity={entity.data} registry={registry.data} />;
}

function display(field: DetailField): ReactNode {
  if (field.ref) return <Link to={`/scheda/${field.ref.id}`}>{field.ref.name}</Link>;
  if (field.type === "bool") return field.value ? "Sì" : "No";
  if (field.type === "url") {
    return (
      <a href={String(field.value)} target="_blank" rel="noreferrer">
        {String(field.value)}
      </a>
    );
  }
  return String(field.value);
}

const filled = (f: DetailField) => f.value !== null && f.value !== "" && !(f.type === "bool" && !f.value);

// campi già scritti sul cartellino, da non ripetere più sotto
const ON_LABEL = new Set([
  "name", "summary", "title_original", "artist_id", "attribution", "date_label", "date_start", "date_end",
  "technique", "materials", "dimensions", "museum_id", "place_id", "inventory_number",
]);

function Sheet({ entity, registry }: { entity: EntityDetail; registry: Registry }) {
  const navigate = useNavigate();
  const confirm = useConfirm();
  const artwork = entity.kind === "artwork";
  const fields = new Map(entity.sections.flatMap((s) => s.fields).map((f) => [f.name, f]));
  const field = (name: string) => {
    const f = fields.get(name);
    return f && filled(f) ? f : null;
  };
  const main = entity.photos.find((p) => p.is_primary) ?? entity.photos[0];

  const remove = useAction(() => api.del(`/api/entities/${entity.id}`), {
    done: "Voce eliminata",
    forget: `/api/entities/${entity.id}`,
    onDone: () => navigate("/esplora", { replace: true }),
  });

  const line = (name: string, prefix?: string) => {
    const f = field(name);
    return f && <p>{prefix && `${prefix} `}{display(f)}</p>;
  };

  const facts = entity.sections
    .filter((s) => s.key === "identity" || s.key === "context")
    .flatMap((s) => s.fields)
    .filter((f) => filled(f) && !ON_LABEL.has(f.name));
  const prose = (key: string) =>
    entity.sections.filter((s) => s.key === key).flatMap((s) => s.fields).filter((f) => filled(f) && f.name !== "name");
  const documented = prose("documented").filter((f) => f.name !== "summary");
  const interpretation = prose("interpretation");

  return (
    <article className="sheet">
      <div className="wall sheet-wall">
        <figure className="picture">
          {main ? (
            // le misure della foto riservano il posto mentre l'immagine arriva, così la pagina non salta
            <img
              src={photoUrl(main.id, "large")}
              alt={entity.name}
              style={{ "--w": main.width, "--r": main.width / main.height } as CSSProperties}
            />
          ) : (
            <span className="noimage large">Ancora nessuna foto</span>
          )}
          {main && (main.caption || main.credit) && (
            <figcaption>{[main.caption, main.credit && `foto di ${main.credit}`].filter(Boolean).join(", ")}</figcaption>
          )}
        </figure>

        <div className="cartellino">
          {artwork ? (
            <p className="author">{field("artist_id") ? display(field("artist_id")!) : "Autore non indicato"}</p>
          ) : (
            <p className="muted">{entity.kind_label}</p>
          )}
          {line("attribution")}
          <h1 className={artwork ? "work" : ""}>{entity.name}</h1>
          {line("title_original")}
          {dating(entity) && <p>{dating(entity)}</p>}
          {line("technique")}
          {line("materials")}
          {line("dimensions")}
          {line("museum_id")}
          {line("place_id")}
          {line("inventory_number", "Inv.")}
          <Personal entity={entity} />
          <div className="actions">
            <Link className="btn secondary" to={`/scheda/${entity.id}/modifica`}>
              <Pencil size={16} /> Modifica
            </Link>
            <button
              type="button"
              className="btn danger"
              onClick={async () => {
                const yes = await confirm({
                  title: `Eliminare «${entity.name}»?`,
                  text: "Spariscono anche le sue foto, gli appunti e i collegamenti, e viene tolta da collezioni e visite.",
                  action: "Elimina per sempre",
                  danger: true,
                });
                if (yes) remove.mutate();
              }}
            >
              <Trash2 size={16} /> Elimina
            </button>
          </div>
        </div>
        <PhotoManager photos={entity.photos} target={{ entity_id: entity.id }} />
      </div>

      <div className="column">
        {entity.summary && <p className="summary">{entity.summary}</p>}

        {facts.length > 0 && (
          <dl className="facts">
            {facts.map((f) => (
              <div key={f.name}>
                <dt>{f.label}</dt>
                <dd>{display(f)}</dd>
              </div>
            ))}
          </dl>
        )}

        {documented.length > 0 && (
          <section className="status-documented prose">
            <h2>Documentazione</h2>
            {documented.map((f) => (
              <div key={f.name}>
                <h3>{f.label}</h3>
                <p className="prewrap">{display(f)}</p>
              </div>
            ))}
          </section>
        )}

        {interpretation.length > 0 && (
          <section className="status-interpretation prose">
            <h2>Analisi e interpretazione</h2>
            <p className="muted">Letture critiche, da distinguere dai fatti documentati.</p>
            {interpretation.map((f) => (
              <div key={f.name}>
                <h3>{f.label}</h3>
                <p className="prewrap">{display(f)}</p>
              </div>
            ))}
          </section>
        )}

        <Works entity={entity} />
        <Assertions entity={entity} registry={registry} />
        <Relations entity={entity} registry={registry} />
        <Notes notes={entity.notes} addUrl={`/api/entities/${entity.id}/notes`} />
        <Tags entity={entity} />
        <Belongs entity={entity} />
      </div>
    </article>
  );
}

const SEEN_LABEL: Record<string, string> = {
  artwork: "Vista dal vivo il",
  museum: "Visitato il",
  place: "Visitato il",
};

function Personal({ entity }: { entity: EntityDetail }) {
  // la data ha senso solo per ciò che si può andare a vedere (o se c'è già, per non nasconderla)
  const seenLabel = SEEN_LABEL[entity.kind] ?? (entity.personal.seen_at ? "Vista il" : null);
  // lo stato resta qui e si invia sempre intero: due modifiche ravvicinate non si cancellano a vicenda
  const [personal, setPersonal] = useState(entity.personal);
  const [seen, setSeen] = useState(entity.personal.seen_at ?? "");
  const save = useAction(
    (next: typeof personal) => api.put(`/api/entities/${entity.id}/personal`, next),
    { queue: `personal-${entity.id}` },
  );
  const change = (patch: Partial<typeof personal>) => {
    const next = { ...personal, ...patch };
    setPersonal(next);
    save.mutate(next);
  };

  return (
    <div className="personal">
      <div>
        <Stars value={personal.rating} onChange={(rating) => change({ rating })} />
        <button
          type="button"
          className="icon fav"
          aria-pressed={personal.favorite}
          aria-label="Preferita"
          onClick={() => change({ favorite: !personal.favorite })}
        >
          <Heart size={20} fill={personal.favorite ? "currentColor" : "none"} />
        </button>
      </div>
      {seenLabel && (
        <label className="seen">
          <span>{seenLabel}</span>
          <input
            type="date"
            max={today()}
            value={seen}
            onChange={(e) => {
              const value = e.target.value;
              setSeen(value);
              // mentre si scrive l'anno passano date come 0002: si salva solo una data completa
              if (value === "" || value >= "1000") change({ seen_at: value || null });
            }}
          />
        </label>
      )}
    </div>
  );
}

const WORKS_FILTER: Record<string, string> = {
  artist: "artist_id",
  museum: "museum_id",
  movement: "movement_id",
  period: "period_id",
  place: "place_id",
  subject: "subject_id",
};

function Works({ entity }: { entity: EntityDetail }) {
  const filter = WORKS_FILTER[entity.kind];
  const works = useGet<EntityPageData>(
    `/api/entities?kind=artwork&${filter}=${entity.id}&sort=date&limit=60`,
    !!filter,
  );
  if (!filter || !works.data?.items.length) return null;
  return (
    <section>
      <h2>Opere in archivio</h2>
      <ul className="grid">
        {works.data.items.map((item) => (
          <Hung key={item.id} entity={item} />
        ))}
      </ul>
      {works.data.total > works.data.items.length && (
        <Link to={`/esplora?kind=artwork&${filter}=${entity.id}`}>Vedi tutte le {works.data.total} opere</Link>
      )}
    </section>
  );
}

function Tags({ entity }: { entity: EntityDetail }) {
  const [text, setText] = useState(entity.tags.join(", "));
  const save = useAction(
    () => api.put(`/api/entities/${entity.id}/tags`, { tags: text.split(",").map((t) => t.trim()).filter(Boolean) }),
    { done: "Etichette salvate" },
  );
  return (
    <section>
      <h2>Etichette</h2>
      {entity.tags.length > 0 && (
        <p className="chips">
          {entity.tags.map((tag) => (
            <Link key={tag} className="chip" to={`/esplora?tag=${encodeURIComponent(tag)}`}>
              {tag}
            </Link>
          ))}
        </p>
      )}
      <form
        className="inline"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <Field label="Etichette, separate da virgole">
          <input value={text} onChange={(e) => setText(e.target.value)} />
        </Field>
        <button className="btn secondary">Salva etichette</button>
      </form>
    </section>
  );
}

function Belongs({ entity }: { entity: EntityDetail }) {
  const collections = useGet<{ items: Collection[] }>("/api/collections");
  const add = useAction(
    (collectionId: number) => api.post(`/api/collections/${collectionId}/items`, { entity_id: entity.id }),
    { done: "Aggiunta alla collezione" },
  );
  const inside = new Set(entity.collections.map((c) => c.id));
  const others = collections.data?.items.filter((c) => !inside.has(c.id)) ?? [];
  // per un museo contano anche le visite fatte lì, non solo quelle in cui compare come voce
  const visits = useGet<{ items: Visit[] }>("/api/visits", entity.kind === "museum");
  const here = visits.data?.items.filter((v) => v.museum_id === entity.id) ?? [];
  return (
    <section>
      <h2>Collezioni e visite</h2>
      <ul className="plain">
        {entity.collections.map((c) => (
          <li key={c.id}>
            Nella collezione <Link to={`/collezioni/${c.id}`}>{c.name}</Link>
          </li>
        ))}
        {here.map((v) => (
          <li key={`qui-${v.id}`}>
            <Link to={`/diario/${v.id}`}>Visita del {formatDate(v.visit_date)}</Link>
          </li>
        ))}
        {entity.visits.map((v) => (
          <li key={v.id}>
            Incontrata il <Link to={`/diario/${v.id}`}>{formatDate(v.visit_date)}</Link>, {v.museum_name}
          </li>
        ))}
      </ul>
      {others.length > 0 ? (
        <Field label="Aggiungi a una collezione">
          <select value="" onChange={(e) => e.target.value && add.mutate(Number(e.target.value))}>
            <option value="">Scegli…</option>
            {others.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </Field>
      ) : (
        entity.collections.length === 0 && <Link to="/collezioni">Crea la tua prima collezione</Link>
      )}
    </section>
  );
}
