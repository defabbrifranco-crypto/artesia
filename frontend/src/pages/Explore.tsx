// Ricerca e sfoglio, con filtri combinabili conservati nell'indirizzo della pagina.
import { useInfiniteQuery } from "@tanstack/react-query";
import { Search, SlidersHorizontal } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import { useDebounced, useGet, useRegistry } from "../api/hooks";
import type { EntityDetail, EntityPageData } from "../api/types";
import { EntityPicker } from "../components/EntityPicker";
import { EntityRow, Hung } from "../components/entity";
import { Empty, ErrorBox, Field, Loading } from "../components/ui";

const REF_FILTERS = [
  { param: "artist_id", kind: "artist", label: "Artista" },
  { param: "museum_id", kind: "museum", label: "Museo" },
  { param: "movement_id", kind: "movement", label: "Movimento" },
  { param: "period_id", kind: "period", label: "Periodo" },
  { param: "place_id", kind: "place", label: "Luogo" },
  { param: "subject_id", kind: "subject", label: "Soggetto" },
];

export default function Explore() {
  const [params, setParams] = useSearchParams();
  const registry = useRegistry();
  const kind = params.get("kind") ?? "";
  const urlQuery = params.get("q") ?? "";
  const [text, setText] = useState(urlQuery);
  const debounced = useDebounced(text);

  const set = (key: string, value: string) =>
    setParams(
      (previous) => {
        const next = new URLSearchParams(previous);
        if (value) next.set(key, value);
        else next.delete(key);
        return next;
      },
      { replace: true },
    );

  useEffect(() => {
    if (debounced === text && debounced.trim() !== urlQuery) set("q", debounced.trim());
    // eslint: si reagisce solo a ciò che viene digitato
  }, [debounced]);
  useEffect(() => {
    if (urlQuery !== text.trim()) setText(urlQuery);
  }, [urlQuery]);

  const query = new URLSearchParams(params);
  if (!query.get("sort")) query.set("sort", urlQuery ? "relevance" : "name");
  query.set("limit", "24");
  const results = useInfiniteQuery({
    queryKey: ["explore", query.toString()],
    queryFn: ({ pageParam }) => api.get<EntityPageData>(`/api/entities?${query}&offset=${pageParam}`),
    initialPageParam: 0,
    getNextPageParam: (last) =>
      last.offset + last.items.length < last.total ? last.offset + last.items.length : undefined,
  });

  const items = results.data?.pages.flatMap((p) => p.items) ?? [];
  const total = results.data?.pages[0]?.total ?? 0;
  const filterCount = [...params.keys()].filter((k) => !["q", "kind", "sort"].includes(k)).length;
  const artworkGrid = kind === "artwork";
  // aperto o chiuso lo decide chi guarda: non deve chiudersi mentre si cancella un valore
  const [filtersOpen, setFiltersOpen] = useState(filterCount > 0);

  return (
    <>
      <h1>Esplora</h1>
      <div className="bigsearch" role="search">
        <Search size={22} aria-hidden="true" />
        <input
          type="search"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Titolo, autore o parole chiave…"
          aria-label="Cerca"
        />
      </div>

      <div className="tabs" role="group" aria-label="Tipo di voce">
        <button type="button" aria-pressed={!kind} onClick={() => set("kind", "")}>
          Tutto
        </button>
        {registry.data?.kinds.map((k) => (
          <button key={k.name} type="button" aria-pressed={kind === k.name} onClick={() => set("kind", k.name)}>
            {k.label_plural}
          </button>
        ))}
      </div>

      <details className="filters" open={filtersOpen} onToggle={(e) => setFiltersOpen(e.currentTarget.open)}>
        <summary>
          <SlidersHorizontal size={16} /> Filtri{filterCount > 0 && ` (${filterCount})`}
        </summary>
        <div className="filtergrid">
          {REF_FILTERS.map((filter) => (
            <RefFilter key={filter.param} {...filter} value={params.get(filter.param)} onChange={set} />
          ))}
          <Field label="Tipo di oggetto">
            <select value={params.get("object_type") ?? ""} onChange={(e) => set("object_type", e.target.value)}>
              <option value="">Tutti</option>
              {registry.data?.kinds
                .find((k) => k.name === "artwork")
                ?.fields.find((f) => f.name === "object_type")
                ?.options?.map((o) => (
                  <option key={o} value={o}>
                    {o}
                  </option>
                ))}
            </select>
          </Field>
          <Field label="Tecnica">
            <input value={params.get("technique") ?? ""} onChange={(e) => set("technique", e.target.value)} />
          </Field>
          <Field label="Dall'anno">
            <input
              inputMode="numeric"
              value={params.get("date_from") ?? ""}
              onChange={(e) => set("date_from", e.target.value.replace(/[^\d-]/g, ""))}
            />
          </Field>
          <Field label="All'anno">
            <input
              inputMode="numeric"
              value={params.get("date_to") ?? ""}
              onChange={(e) => set("date_to", e.target.value.replace(/[^\d-]/g, ""))}
            />
          </Field>
          <Field label="Etichetta">
            <input value={params.get("tag") ?? ""} onChange={(e) => set("tag", e.target.value)} />
          </Field>
          <Field label="Viste dal vivo">
            <select value={params.get("seen") ?? ""} onChange={(e) => set("seen", e.target.value)}>
              <option value="">Tutte</option>
              <option value="true">Solo quelle viste</option>
              <option value="false">Mai viste</option>
            </select>
          </Field>
          <label className="check">
            <input
              type="checkbox"
              checked={params.get("favorite") === "true"}
              onChange={(e) => set("favorite", e.target.checked ? "true" : "")}
            />
            Solo preferite
          </label>
        </div>
        {filterCount > 0 && (
          <button
            type="button"
            className="btn quiet"
            onClick={() => setParams(kind ? { kind } : {}, { replace: true })}
          >
            Togli tutti i filtri
          </button>
        )}
      </details>

      <div className="resultbar">
        <p className="muted" role="status">
          {results.data && `${total} ${total === 1 ? "voce" : "voci"}`}
        </p>
        <label>
          Ordina per{" "}
          <select value={query.get("sort")!} onChange={(e) => set("sort", e.target.value)}>
            <option value="relevance">Pertinenza</option>
            <option value="name">Nome</option>
            <option value="date">Datazione</option>
            <option value="newest">Aggiunte di recente</option>
            <option value="oldest">Aggiunte per prime</option>
          </select>
        </label>
      </div>

      {results.isError && <ErrorBox error={results.error} />}
      {results.isPending && <Loading />}
      {results.data && items.length === 0 && (
        <Empty title="Nessuna voce corrisponde. Prova con meno parole o togli qualche filtro." />
      )}
      {artworkGrid ? (
        <ul className="grid">
          {items.map((item) => (
            <Hung key={item.id} entity={item} />
          ))}
        </ul>
      ) : (
        <ul className="rows">
          {items.map((item) => (
            <EntityRow
              key={item.id}
              entity={item}
              detail={item.snippet && <span className="snippet">{item.snippet.replace(/[[\]]/g, "")}</span>}
            />
          ))}
        </ul>
      )}
      {results.hasNextPage && (
        <button type="button" className="btn secondary" onClick={() => results.fetchNextPage()}>
          Mostra altre
        </button>
      )}
    </>
  );
}

function RefFilter({ param, kind, label, value, onChange }: {
  param: string;
  kind: string;
  label: string;
  value: string | null;
  onChange: (key: string, value: string) => void;
}) {
  const current = useGet<EntityDetail>(`/api/entities/${value}`, !!value);
  const ref = value ? { id: Number(value), name: current.data?.name ?? "…", kind } : null;
  return (
    <EntityPicker
      label={label}
      kind={kind}
      value={ref}
      allowCreate={false}
      onChange={(next) => onChange(param, next ? String(next.id) : "")}
    />
  );
}
