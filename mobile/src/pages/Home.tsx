import { ChevronRight, Plus } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { formatDate, nameKey, text, today, type Visit } from "../model";
import { read } from "../prefs";
import { coversByCard, createVisit, useStore, visitCover } from "../store";
import { hasNews } from "../transfer";
import { Framed, Suggest, toast, TopBar } from "../ui";

const newestFirst = (a: Visit, b: Visit) =>
  b.visit_date.localeCompare(a.visit_date) || b.createdAt.localeCompare(a.createdAt);

export function VisitList({ visits }: { visits: Visit[] }) {
  const state = useStore();
  const covers = coversByCard(state);
  return (
    <ul className="visits">
      {[...visits].sort(newestFirst).map((visit) => {
        const count = visit.items.length;
        return (
          <li key={visit.uid}>
            <Link to={`/visita/${visit.uid}`}>
              <Framed photo={visitCover(state, visit, covers)} />
              <span className="tag">
                <span className="tag-title">{visit.museum_name}</span>
                <span className="tag-sub">{[visit.city, formatDate(visit.visit_date)].filter(Boolean).join(", ")}</span>
                <span className="tag-sub">{count === 1 ? "1 opera" : `${count} opere`}</span>
              </span>
              <ChevronRight size={20} aria-hidden />
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

export function Home() {
  const state = useStore();
  const visits = [...state.visits.values()];
  return (
    <>
      <header className="wall home">
        <h1>ARTESIA</h1>
        <p>Il diario delle tue visite ai musei</p>
        <Link className="btn onwall big" to="/nuova-visita">
          <Plus size={22} aria-hidden /> Nuova visita
        </Link>
      </header>
      <main>
        {visits.length > 0 && hasNews(read("lastSent", "")) ? (
          <Link className="notice" to="/altro">
            Hai cose nuove da portare sul PC
            <ChevronRight size={20} aria-hidden />
          </Link>
        ) : null}
        {visits.length ? (
          <VisitList visits={visits} />
        ) : (
          <div className="empty">
            <p>Qui compaiono le tue visite. Quando entri in un museo tocca «Nuova visita».</p>
            <p>
              Hai già opere e visite sul PC? <Link to="/altro">Carica il tuo archivio</Link>.
            </p>
          </div>
        )}
      </main>
    </>
  );
}

export function NewVisit() {
  const state = useStore();
  const navigate = useNavigate();
  const [museum, setMuseum] = useState("");
  const [city, setCity] = useState("");
  const [date, setDate] = useState(today);
  const museums = [...state.cards.values()]
    .filter((c) => c.kind === "museum")
    .map((c) => ({ id: c.uid, label: text(c.values.name), detail: text(c.values.city) }));

  return (
    <>
      <TopBar title="Nuova visita" />
      <main>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (!nameKey(museum)) {
              toast("Scrivi il nome del museo.");
              return;
            }
            const visit = createVisit({ museum_name: museum, city, visit_date: date });
            navigate(`/visita/${visit.uid}`, { replace: true });
          }}
        >
          <Suggest
            label="Museo"
            value={museum}
            onChange={setMuseum}
            options={museums}
            onPick={(option) => setCity(option.detail ?? "")}
            placeholder="Galleria, museo, chiesa…"
            capitalize="words"
            autoFocus
          />
          <label className="field">
            <span>Città</span>
            <input value={city} onChange={(e) => setCity(e.target.value)} autoComplete="off" autoCapitalize="words" />
          </label>
          <label className="field">
            <span>Data</span>
            <input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
          </label>
          <button type="submit" className="btn primary big">
            Inizia la visita
          </button>
        </form>
      </main>
    </>
  );
}
