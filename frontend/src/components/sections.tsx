// Appunti, collegamenti e informazioni con fonte.
import { Link2, Plus, X } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api } from "../api/client";
import { useAction, useGet } from "../api/hooks";
import type { EntityDetail, Note, Ref, Registry, Source } from "../api/types";
import { formatDate } from "../format";
import { EntityPicker } from "./EntityPicker";
import { EntityRow } from "./entity";
import { Dialog, useConfirm } from "./feedback";
import { Field } from "./ui";

export function Notes({ notes, addUrl }: { notes: Note[]; addUrl: string }) {
  const [body, setBody] = useState("");
  const add = useAction(() => api.post(addUrl, { body }), { done: "Appunto salvato", onDone: () => setBody("") });
  return (
    <section>
      <h2>Appunti</h2>
      <ul className="plain">
        {notes.map((note) => (
          <NoteItem key={note.id} note={note} />
        ))}
      </ul>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (body.trim()) add.mutate();
        }}
      >
        <Field label="Nuovo appunto">
          <textarea rows={3} value={body} onChange={(e) => setBody(e.target.value)} />
        </Field>
        <button className="btn secondary" disabled={!body.trim() || add.isPending}>
          Salva appunto
        </button>
      </form>
    </section>
  );
}

function NoteItem({ note }: { note: Note }) {
  const confirm = useConfirm();
  const [editing, setEditing] = useState(false);
  const [body, setBody] = useState(note.body);
  const save = useAction(() => api.patch(`/api/notes/${note.id}`, { body }), {
    done: "Appunto salvato",
    onDone: () => setEditing(false),
  });
  const remove = useAction(() => api.del(`/api/notes/${note.id}`), { done: "Appunto eliminato" });

  if (editing) {
    return (
      <li className="note">
        <textarea rows={4} aria-label="Testo dell'appunto" value={body} onChange={(e) => setBody(e.target.value)} />
        <div className="actions">
          <button type="button" className="btn primary" disabled={!body.trim()} onClick={() => save.mutate()}>
            Salva
          </button>
          <button type="button" className="btn quiet" onClick={() => setEditing(false)}>
            Annulla
          </button>
        </div>
      </li>
    );
  }
  return (
    <li className="note">
      <p className="prewrap">{note.body}</p>
      <div className="actions">
        <small className="muted">{formatDate(note.created_at)}</small>
        <button type="button" className="btn quiet" onClick={() => setEditing(true)}>
          Modifica
        </button>
        <button
          type="button"
          className="btn danger"
          onClick={async () => {
            if (await confirm({ title: "Eliminare l'appunto?", action: "Elimina appunto", danger: true })) {
              remove.mutate();
            }
          }}
        >
          Elimina
        </button>
      </div>
    </li>
  );
}

export function Relations({ entity, registry }: { entity: EntityDetail; registry: Registry }) {
  const [adding, setAdding] = useState(false);
  const confirm = useConfirm();
  const remove = useAction((id: number) => api.del(`/api/relations/${id}`), { done: "Collegamento rimosso" });
  return (
    <section>
      <h2>Collegamenti</h2>
      {entity.relations.map((group) => (
        <div key={group.type + group.direction}>
          <h3>{group.label}</h3>
          <ul className="rows">
            {group.items.map((item) => (
              <EntityRow key={item.relation_id} entity={item.entity} detail={item.note && <span>{item.note}</span>}>
                <button
                  type="button"
                  className="icon"
                  aria-label={`Rimuovi il collegamento con ${item.entity.name}`}
                  onClick={async () => {
                    if (await confirm({ title: "Rimuovere il collegamento?", action: "Rimuovi", danger: true })) {
                      remove.mutate(item.relation_id);
                    }
                  }}
                >
                  <X size={18} />
                </button>
              </EntityRow>
            ))}
          </ul>
        </div>
      ))}
      <button type="button" className="btn secondary" onClick={() => setAdding(true)}>
        <Link2 size={18} /> Collega a un'altra voce
      </button>
      {adding && <RelationDialog entity={entity} registry={registry} onClose={() => setAdding(false)} />}
    </section>
  );
}

function RelationDialog({ entity, registry, onClose }: {
  entity: EntityDetail;
  registry: Registry;
  onClose: () => void;
}) {
  const types = registry.relation_types.filter((t) => !t.source_kinds || t.source_kinds.includes(entity.kind));
  const [typeName, setTypeName] = useState(types[0]?.name ?? "");
  const type = types.find((t) => t.name === typeName);
  const targetKinds = registry.kinds.filter((k) => !type?.target_kinds || type.target_kinds.includes(k.name));
  const [chosenKind, setChosenKind] = useState("");
  const kind = targetKinds.some((k) => k.name === chosenKind) ? chosenKind : (targetKinds[0]?.name ?? "");
  const [target, setTarget] = useState<Ref | null>(null);
  const [note, setNote] = useState("");

  const add = useAction(
    () => api.post(`/api/entities/${entity.id}/relations`, {
      type: typeName,
      target_id: target!.id,
      note: note.trim() || null,
    }),
    { done: "Collegamento aggiunto", onDone: onClose },
  );

  return (
    <Dialog title="Nuovo collegamento" onClose={onClose}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (target) add.mutate();
        }}
      >
        <Field label={`${entity.name}…`}>
          <select
            value={typeName}
            onChange={(e) => {
              setTypeName(e.target.value);
              setTarget(null);
            }}
          >
            {types.map((t) => (
              <option key={t.name} value={t.name}>
                {t.label}
              </option>
            ))}
          </select>
        </Field>
        {targetKinds.length > 1 && (
          <Field label="Tipo di voce">
            <select
              value={kind}
              onChange={(e) => {
                setChosenKind(e.target.value);
                setTarget(null);
              }}
            >
              {targetKinds.map((k) => (
                <option key={k.name} value={k.name}>
                  {k.label}
                </option>
              ))}
            </select>
          </Field>
        )}
        <EntityPicker label="Voce da collegare" kind={kind} value={target} onChange={setTarget} exclude={[entity.id]} />
        <Field label="Nota (facoltativa)">
          <input value={note} onChange={(e) => setNote(e.target.value)} />
        </Field>
        <div className="actions">
          <button className="btn primary" disabled={!target || add.isPending}>
            Collega
          </button>
        </div>
      </form>
    </Dialog>
  );
}

export function Assertions({ entity, registry }: { entity: EntityDetail; registry: Registry }) {
  const [adding, setAdding] = useState(false);
  const confirm = useConfirm();
  const remove = useAction((id: number) => api.del(`/api/assertions/${id}`), { done: "Informazione eliminata" });
  return (
    <section>
      <h2>Informazioni con fonte</h2>
      <ul className="plain">
        {entity.assertions.map((a) => (
          <li key={a.id} className={`assertion status-${a.status}`}>
            <div>
              <strong>{a.field}</strong>
              <p className="prewrap">{a.value}</p>
              <small>
                <span className="status">{registry.assertion_statuses[a.status] ?? a.status}</span>
                {a.reliability && `, affidabilità ${registry.reliability_levels[a.reliability]?.toLowerCase()}`}
                {a.source && (
                  <>
                    . Fonte:{" "}
                    {a.source.url ? (
                      <a href={a.source.url} target="_blank" rel="noreferrer">
                        {a.source.title}
                      </a>
                    ) : (
                      a.source.title
                    )}
                  </>
                )}
              </small>
              {a.note && <small className="muted">{a.note}</small>}
            </div>
            <button
              type="button"
              className="icon"
              aria-label={`Elimina: ${a.field}`}
              onClick={async () => {
                if (await confirm({ title: "Eliminare l'informazione?", action: "Elimina", danger: true })) {
                  remove.mutate(a.id);
                }
              }}
            >
              <X size={18} />
            </button>
          </li>
        ))}
      </ul>
      <button type="button" className="btn secondary" onClick={() => setAdding(true)}>
        <Plus size={18} /> Aggiungi un'informazione
      </button>
      {adding && <AssertionDialog entity={entity} registry={registry} onClose={() => setAdding(false)} />}
    </section>
  );
}

function AssertionDialog({ entity, registry, onClose }: {
  entity: EntityDetail;
  registry: Registry;
  onClose: () => void;
}) {
  const sources = useGet<{ items: Source[] }>("/api/sources");
  const [form, setForm] = useState({ field: "", value: "", status: "documented", reliability: "", source: "", title: "" });
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm({ ...form, [key]: e.target.value });

  const add = useAction(
    async () => {
      let sourceId = form.source && form.source !== "new" ? Number(form.source) : null;
      if (form.source === "new") {
        const source = await api.post<Source>("/api/sources", { title: form.title.trim() });
        sourceId = source.id;
        // se il passo successivo fallisce, un secondo tentativo riusa la fonte già creata
        setForm((f) => ({ ...f, source: String(source.id) }));
      }
      return api.post(`/api/entities/${entity.id}/assertions`, {
        field: form.field.trim(),
        value: form.value.trim(),
        status: form.status,
        reliability: form.reliability || null,
        source_id: sourceId,
      });
    },
    { done: "Informazione aggiunta", onDone: onClose },
  );

  const submit = (event: FormEvent) => {
    event.preventDefault();
    add.mutate();
  };
  const labels = entity.sections.flatMap((s) => s.fields.map((f) => f.label));

  return (
    <Dialog title="Informazione con fonte" onClose={onClose}>
      <form onSubmit={submit}>
        <Field label="Che cosa riguarda" hint="Per esempio: datazione, attribuzione, provenienza">
          <input required maxLength={64} value={form.field} onChange={set("field")} list="assertion-fields" />
        </Field>
        <datalist id="assertion-fields">
          {labels.map((label) => (
            <option key={label} value={label} />
          ))}
        </datalist>
        <Field label="Che cosa si afferma">
          <textarea required rows={3} value={form.value} onChange={set("value")} />
        </Field>
        <div className="columns">
          <Field label="Statuto">
            <select value={form.status} onChange={set("status")}>
              {Object.entries(registry.assertion_statuses).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Affidabilità">
            <select value={form.reliability} onChange={set("reliability")}>
              <option value="">Non indicata</option>
              {Object.entries(registry.reliability_levels).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <Field label="Fonte">
          <select value={form.source} onChange={set("source")}>
            <option value="">Nessuna</option>
            {sources.data?.items.map((s) => (
              <option key={s.id} value={s.id}>
                {s.title}
              </option>
            ))}
            <option value="new">Nuova fonte…</option>
          </select>
        </Field>
        {form.source === "new" && (
          <Field label="Titolo della nuova fonte">
            <input required maxLength={500} value={form.title} onChange={set("title")} />
          </Field>
        )}
        <div className="actions">
          <button className="btn primary" disabled={add.isPending}>
            Aggiungi
          </button>
        </div>
      </form>
    </Dialog>
  );
}
