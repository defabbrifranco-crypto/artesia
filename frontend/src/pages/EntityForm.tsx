// Scelta del tipo di voce e modulo di inserimento, costruito dal registro del backend.
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, ApiError } from "../api/client";
import { useAction, useGet, useRegistry } from "../api/hooks";
import type { EntityDetail, FieldDef, KindDef, Ref, Registry } from "../api/types";
import { EntityPicker } from "../components/EntityPicker";
import { useToast } from "../components/feedback";
import { ErrorBox, Field, Loading } from "../components/ui";

export function NewChooser() {
  const registry = useRegistry();
  if (!registry.data) return <Loading />;
  return (
    <div className="column">
      <h1>Cosa vuoi aggiungere?</h1>
      <ul className="choices">
        <li>
          <Link to="/diario?nuova=1">
            <strong>Una visita a un museo</strong>
            <span>Data, luogo e le opere che hai incontrato</span>
          </Link>
        </li>
        {registry.data.kinds.map((kind) => (
          <li key={kind.name}>
            <Link to={`/nuovo/${kind.name}`}>
              <strong>{kind.label}</strong>
              <span>{kind.description}</span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function EntityForm() {
  const { id, kind: kindParam } = useParams();
  const editing = id !== undefined;
  const registry = useRegistry();
  const existing = useGet<EntityDetail>(`/api/entities/${id}`, editing);
  if (existing.isError) return <ErrorBox error={existing.error} />;
  if (!registry.data || (editing && !existing.data)) return <Loading />;
  const kind = registry.data.kinds.find((k) => k.name === (existing.data?.kind ?? kindParam));
  if (!kind) return <ErrorBox error={new Error("Tipo di voce sconosciuto.")} />;
  return <Form key={id ?? kind.name} kind={kind} entity={existing.data} registry={registry.data} />;
}

type Value = string | boolean | Ref | null;

function initialValue(field: FieldDef, entity: EntityDetail | undefined): Value {
  const current = entity?.sections.flatMap((s) => s.fields).find((f) => f.name === field.name);
  if (field.type === "ref") return current?.ref ?? null;
  if (field.type === "bool") return Boolean(current?.value);
  return current?.value === null || current?.value === undefined ? "" : String(current.value);
}

function Form({ kind, entity, registry }: { kind: KindDef; entity?: EntityDetail; registry: Registry }) {
  const navigate = useNavigate();
  const toast = useToast();
  const [values, setValues] = useState<Record<string, Value>>(() =>
    Object.fromEntries(kind.fields.map((f) => [f.name, initialValue(f, entity)])),
  );
  const [tags, setTags] = useState(entity?.tags.join(", ") ?? "");
  const [photo, setPhoto] = useState<File | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});

  const save = useAction(
    async () => {
      const data: Record<string, unknown> = {};
      for (const field of kind.fields) {
        const value = values[field.name];
        let out: unknown = value;
        if (field.type === "ref") out = (value as Ref | null)?.id ?? null;
        else if (field.type !== "bool") out = (value as string).trim() || null;
        // in italiano i decimali si scrivono con la virgola
        if (field.type === "number" && typeof out === "string") out = out.replace(",", ".");
        if (entity || out !== null) data[field.name] = out;
      }
      const body = { data, tags: tags.split(",").map((t) => t.trim()).filter(Boolean) };
      const saved = entity
        ? await api.patch<EntityDetail>(`/api/entities/${entity.id}`, body)
        : await api.post<EntityDetail>("/api/entities", { kind: kind.name, ...body });
      if (photo) {
        const form = new FormData();
        form.set("file", photo);
        form.set("entity_id", String(saved.id));
        form.set("is_primary", "true");
        // la scheda è già salvata: un problema con la foto non deve farla creare due volte
        await api.post("/api/photos", form).catch((error: Error) => toast(error.message, "error"));
      }
      return saved;
    },
    { done: "Scheda salvata", onDone: (saved) => navigate(`/scheda/${saved.id}`, { replace: true }) },
  );

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setErrors({});
    save.mutate(undefined, {
      onError: (error) => {
        if (error instanceof ApiError && Array.isArray(error.details)) {
          setErrors(Object.fromEntries(error.details.map((d) => [d.field, d.message])));
        }
      },
    });
  };

  const set = (name: string, value: Value) => setValues((v) => ({ ...v, [name]: value }));

  const input = (field: FieldDef) => {
    const label = field.name === "name" ? kind.name_label : field.label;
    const value = values[field.name];
    if (field.type === "ref") {
      return (
        <div key={field.name}>
          <EntityPicker
            label={label}
            kind={field.ref_kind ?? null}
            value={value as Ref | null}
            onChange={(ref) => set(field.name, ref)}
          />
          {errors[field.name] && <small className="error">{errors[field.name]}</small>}
        </div>
      );
    }
    if (field.type === "bool") {
      return (
        <label key={field.name} className="check">
          <input type="checkbox" checked={value as boolean} onChange={(e) => set(field.name, e.target.checked)} />
          {label}
        </label>
      );
    }
    const common = {
      value: value as string,
      placeholder: field.placeholder ?? undefined,
      required: field.name === "name",
    };
    const onChange = (e: { target: { value: string } }) => set(field.name, e.target.value);
    return (
      <Field key={field.name} label={label} error={errors[field.name]}>
        {field.type === "longtext" ? (
          <textarea rows={4} {...common} onChange={onChange} />
        ) : field.type === "select" ? (
          <select {...common} onChange={onChange}>
            <option value="">Non indicato</option>
            {field.options?.map((option) => (
              <option key={option} value={option}>
                {option}
              </option>
            ))}
          </select>
        ) : (
          <input
            {...common}
            type={field.type === "url" ? "url" : "text"}
            inputMode={field.type === "number" ? "decimal" : field.type === "year" ? "numeric" : undefined}
            onChange={onChange}
          />
        )}
      </Field>
    );
  };

  const name = kind.fields.find((f) => f.name === "name")!;
  const sections = Object.entries(registry.sections)
    .map(([key, label]) => ({ key, label, fields: kind.fields.filter((f) => f.section === key && f.name !== "name") }))
    .filter((s) => s.fields.length > 0);

  return (
    <form className="column" onSubmit={submit}>
      <h1>{entity ? `Modifica «${entity.name}»` : `Nuova voce: ${kind.label.toLowerCase()}`}</h1>
      {input(name)}
      {!entity && ["artwork", "artist", "museum"].includes(kind.name) && (
        <Field label="Foto (facoltativa)">
          <input type="file" accept="image/*" onChange={(e) => setPhoto(e.target.files?.[0] ?? null)} />
        </Field>
      )}
      <p className="muted">Solo il nome è obbligatorio: il resto si può completare quando vuoi.</p>
      {sections.map((section, index) => (
        <details key={section.key} open={index < 2 || section.fields.some((f) => values[f.name])}>
          <summary>{section.label}</summary>
          {section.fields.map(input)}
        </details>
      ))}
      <Field label="Etichette, separate da virgole">
        <input value={tags} onChange={(e) => setTags(e.target.value)} />
      </Field>
      <div className="actions sticky">
        <button className="btn primary" disabled={save.isPending}>
          {entity ? "Salva le modifiche" : "Salva la scheda"}
        </button>
        <button type="button" className="btn quiet" onClick={() => navigate(-1)}>
          Annulla
        </button>
      </div>
    </form>
  );
}
