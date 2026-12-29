import { Link, useSearchParams } from "react-router-dom";
import { KIND_LABELS } from "../labels";
import { cardName, nameKey, text, type Card } from "../model";
import { coversByCard, useStore } from "../store";
import { Hung } from "../ui";
import { VisitList } from "./Home";

const byName = (a: Card, b: Card) => cardName(a).localeCompare(cardName(b), "it");

export function Works() {
  const state = useStore();
  const [params, setParams] = useSearchParams();
  const filter = params.get("filtro") ?? "tutte";
  const covers = coversByCard(state);
  const artworks = [...state.cards.values()].filter((c) => c.kind === "artwork");
  const shown = artworks
    .filter((c) => (filter === "preferite" ? c.personal.favorite : filter === "viste" ? c.personal.seen_at : true))
    .sort(byName);

  return (
    <>
      <header className="page-title">
        <h1>Opere</h1>
      </header>
      <main>
        <div className="chips" role="group" aria-label="Quali opere">
          {[
            ["tutte", "Tutte"],
            ["viste", "Viste dal vivo"],
            ["preferite", "Preferite"],
          ].map(([value, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={filter === value}
              onClick={() => setParams({ filtro: value }, { replace: true })}
            >
              {label}
            </button>
          ))}
        </div>
        {shown.length ? (
          <ul className="grid">
            {shown.map((card) => (
              <Hung
                key={card.uid}
                to={`/scheda/${card.uid}`}
                photo={covers.get(card.uid)}
                title={cardName(card)}
                sub={text(state.cards.get(text(card.values.artist_id))?.values.name)}
              />
            ))}
          </ul>
        ) : (
          <p className="empty">
            {artworks.length
              ? "Nessuna opera in questo elenco."
              : "Le opere arrivano qui quando le aggiungi a una visita o carichi l'archivio del PC."}
          </p>
        )}
      </main>
    </>
  );
}

const SEARCHED = ["name", "title_original", "title_it", "city", "summary", "technique", "nationality", "object_type"];

export function SearchPage() {
  const state = useStore();
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const words = nameKey(query).split(" ").filter(Boolean);
  const matches = (...parts: unknown[]) => {
    const hay = nameKey(parts.map(text).join(" "));
    return words.every((word) => hay.includes(word));
  };
  const covers = coversByCard(state);
  const nameOf = (id: unknown) => text(state.cards.get(text(id))?.values.name);

  const cards = words.length
    ? [...state.cards.values()]
        .filter((c) =>
          matches(
            ...SEARCHED.map((key) => c.values[key]),
            nameOf(c.values.artist_id),
            nameOf(c.values.museum_id),
            ...c.notes.map((n) => n.body),
          ),
        )
        .sort(byName)
    : [];
  const visits = words.length
    ? [...state.visits.values()].filter((v) =>
        matches(v.museum_name, v.city, v.notes, ...v.items.map((i) => i.note), ...(v.entries ?? []).map((e) => e.body)),
      )
    : [];

  const artworks = cards.filter((c) => c.kind === "artwork");
  const rest = cards.filter((c) => c.kind !== "artwork");

  return (
    <>
      <header className="page-title">
        <h1>Cerca</h1>
      </header>
      <main>
        <label className="field">
          <span>Titolo, autore, museo, città o appunti</span>
          <input
            type="search"
            value={query}
            enterKeyHint="search"
            onChange={(e) => setParams(e.target.value ? { q: e.target.value } : {}, { replace: true })}
          />
        </label>

        {artworks.length ? (
          <section>
            <h2>Opere</h2>
            <ul className="grid">
              {artworks.map((card) => (
                <Hung
                  key={card.uid}
                  to={`/scheda/${card.uid}`}
                  photo={covers.get(card.uid)}
                  title={cardName(card)}
                  sub={nameOf(card.values.artist_id)}
                />
              ))}
            </ul>
          </section>
        ) : null}
        {rest.length ? (
          <section>
            <h2>Artisti, musei e altre schede</h2>
            <ul className="rows">
              {rest.map((card) => (
                <li key={card.uid}>
                  <Link to={`/scheda/${card.uid}`}>
                    <span>{cardName(card)}</span>
                    <small>{KIND_LABELS[card.kind] ?? card.kind}</small>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        ) : null}
        {visits.length ? (
          <section>
            <h2>Visite</h2>
            <VisitList visits={visits} />
          </section>
        ) : null}
        {words.length && !cards.length && !visits.length ? <p className="empty">Nessun risultato per «{query}».</p> : null}
      </main>
    </>
  );
}
