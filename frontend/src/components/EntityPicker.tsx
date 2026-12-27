// Scelta di una voce dell'archivio scrivendone il nome; se manca, la si crea lì.
import { Plus, X } from "lucide-react";
import { useId, useState, type KeyboardEvent } from "react";
import { api } from "../api/client";
import { useAction, useDebounced, useGet, useRegistry } from "../api/hooks";
import type { EntityDetail, EntityPageData, Ref } from "../api/types";
import { subtitle } from "../format";

type Props = {
  label: string;
  kind: string | null;
  value: Ref | null;
  onChange: (value: Ref | null) => void;
  allowCreate?: boolean;
  createData?: Record<string, unknown>;
  exclude?: number[];
  placeholder?: string;
};

export function EntityPicker({
  label, kind, value, onChange, allowCreate = true, createData, exclude = [], placeholder,
}: Props) {
  const id = useId();
  const [term, setTerm] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const query = useDebounced(term.trim(), 200);
  const registry = useRegistry();

  const params = new URLSearchParams({ limit: "8", sort: query ? "relevance" : "name" });
  if (kind) params.set("kind", kind);
  if (query) params.set("q", query);
  const results = useGet<EntityPageData>(`/api/entities?${params}`, open);
  const items = (results.data?.items ?? []).filter((item) => !exclude.includes(item.id));

  const name = term.trim();
  const canCreate =
    allowCreate && !!kind && !!name && !items.some((i) => i.name.toLowerCase() === name.toLowerCase());

  const choose = (ref: Ref) => {
    onChange(ref);
    setTerm("");
    setOpen(false);
  };
  const create = useAction(
    () => api.post<EntityDetail>("/api/entities", { kind, data: { ...createData, name } }),
    { done: `Aggiunto: ${name}`, onDone: (e) => choose({ id: e.id, name: e.name, kind: e.kind }) },
  );

  const count = items.length + (canCreate ? 1 : 0);
  const pick = (index: number) => {
    const item = items[index];
    if (item) choose({ id: item.id, name: item.name, kind: item.kind });
    else if (canCreate && !create.isPending) create.mutate();
  };

  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      setOpen(true);
      const step = event.key === "ArrowDown" ? 1 : -1;
      setActive((a) => (count ? (a + step + count) % count : 0));
    } else if (event.key === "Enter") {
      event.preventDefault();
      if (open && count) pick(active);
    } else if (event.key === "Escape" && open) {
      event.preventDefault();
      setOpen(false);
    }
  };

  const createLabel = registry.data?.kinds.find((k) => k.name === kind)?.label.toLowerCase();

  return (
    <div className="field picker">
      <label htmlFor={id}>{label}</label>
      {value ? (
        <span className="chosen">
          {value.name}
          <button type="button" className="icon" aria-label={`Togli ${value.name}`} onClick={() => onChange(null)}>
            <X size={16} />
          </button>
        </span>
      ) : (
        <>
          <input
            id={id}
            value={term}
            placeholder={placeholder ?? "Scrivi per cercare"}
            autoComplete="off"
            role="combobox"
            aria-expanded={open}
            aria-controls={`${id}-list`}
            onFocus={() => setOpen(true)}
            onClick={() => setOpen(true)}
            onBlur={() => setOpen(false)}
            onChange={(e) => {
              setTerm(e.target.value);
              setOpen(true);
              setActive(0);
            }}
            onKeyDown={onKeyDown}
          />
          {open && count > 0 && (
            <ul id={`${id}-list`} role="listbox" onMouseDown={(e) => e.preventDefault()}>
              {items.map((item, index) => (
                <li key={item.id} role="option" aria-selected={index === active} onClick={() => pick(index)}>
                  <span>{item.name}</span>
                  <small>{subtitle(item)}</small>
                </li>
              ))}
              {canCreate && (
                <li role="option" aria-selected={active === items.length} onClick={() => pick(items.length)}>
                  <span>
                    <Plus size={14} /> Crea «{name}»
                  </span>
                  <small>nuova voce: {createLabel}</small>
                </li>
              )}
            </ul>
          )}
        </>
      )}
    </div>
  );
}
