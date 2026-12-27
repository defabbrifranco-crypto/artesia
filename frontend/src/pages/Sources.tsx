// Fonti documentarie: libri, cataloghi, siti, targhette.
import { useState, type FormEvent } from "react";
import { api } from "../api/client";
import { useAction, useGet, useRegistry } from "../api/hooks";
import type { Registry, Source } from "../api/types";
import { Dialog, useConfirm } from "../components/feedback";
import { Empty, ErrorBox, Field, Loading } from "../components/ui";
import { formatDate, today } from "../format";

export default function Sources() {
  const sources = useGet<{ items: Source[] }>("/api/sources");
  const registry = useRegistry();
  const confirm = useConfirm();
  const [editing, setEditing] = useState<Source | "new" | null>(null);
  const remove = useAction((id: number) => api.del(`/api/sources/${id}`), { done: "Fonte eliminata" });

  if (sources.isError) return <ErrorBox error={sources.error} />;
  if (!sources.data || !registry.data) return <Loading />;
  const { source_types: types, reliability_levels: levels } = registry.data;

  return (
    <div className="column wide">
      <div className="pagehead">
        <h1>Fonti</h1>
        <button type="button" className="btn primary" onClick={() => setEditing("new")}>
          Nuova fonte
        </button>
      </div>
      {sources.data.items.length === 0 && (
        <Empty title="Registra qui i libri, i cataloghi e i siti da cui vengono le informazioni delle schede." />
      )}
      <ul className="plain">
        {sources.data.items.map((s) => (
          <li key={s.id} className="source">
            <div>
              <strong>{s.title}</strong>
              <p>{[s.author, s.publisher, s.year].filter(Boolean).join(", ")}</p>
              <small className="muted">
                {[
                  s.source_type && types[s.source_type],
                  s.reliability && `affidabilità ${levels[s.reliability]?.toLowerCase()}`,
                  s.accessed_at && `consultata il ${formatDate(s.accessed_at)}`,
                ]
                  .filter(Boolean)
                  .join(", ")}
              </small>
              {s.url && (
                <p>
                  <a href={s.url} target="_blank" rel="noreferrer">
                    {s.url}
                  </a>
                </p>
              )}
              {s.notes && <p className="prewrap">{s.notes}</p>}
            </div>
            <div className="actions">
              <button type="button" className="btn quiet" onClick={() => setEditing(s)}>
                Modifica
              </button>
              <button
                type="button"
                className="btn danger"
                onClick={async () => {
                  const yes = await confirm({
                    title: `Eliminare «${s.title}»?`,
                    text: "Le informazioni che la citano resteranno senza fonte.",
                    action: "Elimina fonte",
                    danger: true,
                  });
                  if (yes) remove.mutate(s.id);
                }}
              >
                Elimina
              </button>
            </div>
          </li>
        ))}
      </ul>
      {editing && (
        <SourceDialog
          source={editing === "new" ? undefined : editing}
          registry={registry.data}
          onClose={() => setEditing(null)}
        />
      )}
    </div>
  );
}

const TEXT_FIELDS = [
  ["title", "Titolo"],
  ["author", "Autore"],
  ["publisher", "Editore o ente"],
  ["year", "Anno"],
  ["url", "Indirizzo web"],
  ["catalog_id", "Codice di catalogo"],
  ["license", "Licenza"],
] as const;

function SourceDialog({ source, registry, onClose }: { source?: Source; registry: Registry; onClose: () => void }) {
  const [form, setForm] = useState<Record<string, string>>(() => {
    const initial: Record<string, string> = {};
    for (const [key] of TEXT_FIELDS) initial[key] = String(source?.[key] ?? "");
    initial.accessed_at = source?.accessed_at ?? "";
    initial.source_type = source?.source_type ?? "";
    initial.reliability = source?.reliability ?? "";
    initial.notes = source?.notes ?? "";
    return initial;
  });
  const save = useAction(
    () => {
      const body: Record<string, unknown> = {};
      for (const [key, value] of Object.entries(form)) body[key] = value.trim() || null;
      if (body.year !== null) body.year = Number(body.year);
      return source ? api.patch(`/api/sources/${source.id}`, body) : api.post("/api/sources", body);
    },
    { done: "Fonte salvata", onDone: onClose },
  );
  const bind = (key: string) => ({
    value: form[key],
    onChange: (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value }),
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };

  return (
    <Dialog title={source ? "Modifica la fonte" : "Nuova fonte"} onClose={onClose}>
      <form onSubmit={submit}>
        {TEXT_FIELDS.map(([key, label]) => (
          <Field key={key} label={label}>
            <input
              {...bind(key)}
              required={key === "title"}
              maxLength={key === "title" ? 500 : undefined}
              type={key === "url" ? "url" : "text"}
              inputMode={key === "year" ? "numeric" : undefined}
              pattern={key === "year" ? "-?\\d{1,4}" : undefined}
              title={key === "year" ? "Solo cifre, per esempio 1998" : undefined}
            />
          </Field>
        ))}
        <Field label="Consultata il">
          <input type="date" max={today()} {...bind("accessed_at")} />
        </Field>
        <Field label="Tipo di fonte">
          <select {...bind("source_type")}>
            <option value="">Non indicato</option>
            {Object.entries(registry.source_types).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Affidabilità">
          <select {...bind("reliability")}>
            <option value="">Non indicata</option>
            {Object.entries(registry.reliability_levels).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Note">
          <textarea rows={3} {...bind("notes")} />
        </Field>
        <div className="actions">
          <button className="btn primary" disabled={save.isPending}>
            Salva fonte
          </button>
        </div>
      </form>
    </Dialog>
  );
}
