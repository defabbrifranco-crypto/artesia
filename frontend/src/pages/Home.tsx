import { Search } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useGet, useRegistry } from "../api/hooks";
import type { Home as HomeData } from "../api/types";
import { Hung } from "../components/entity";
import { ErrorBox, Loading } from "../components/ui";
import { formatDate } from "../format";

export default function Home() {
  const home = useGet<HomeData>("/api/home");
  const registry = useRegistry();
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  if (home.isError) return <ErrorBox error={home.error} />;
  if (!home.data) return <Loading />;
  const { latest_works: works, latest_visits: visits, counts } = home.data;

  return (
    <>
      <form
        className="bigsearch"
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          navigate(`/esplora?q=${encodeURIComponent(q.trim())}`);
        }}
      >
        <Search size={22} aria-hidden="true" />
        <input
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Cerca opere, artisti, musei…"
          aria-label="Cerca nell'archivio"
        />
      </form>

      <section>
        <h1>Ultime opere</h1>
        {works.length > 0 ? (
          <ul className="wall hanging">
            {works.map((work) => (
              <Hung key={work.id} entity={work} />
            ))}
          </ul>
        ) : (
          <div className="wall blank">
            <p>La tua parete è ancora vuota.</p>
            <Link className="btn primary" to="/nuovo/artwork">
              Aggiungi la prima opera
            </Link>
          </div>
        )}
      </section>

      <div className="split">
        <section>
          <h2>Ultime visite</h2>
          {visits.length === 0 && (
            <p>
              Nessuna visita registrata. <Link to="/diario?nuova=1">Registra una visita</Link>
            </p>
          )}
          <ul className="visits">
            {visits.map((visit) => (
              <li key={visit.id}>
                <Link to={`/diario/${visit.id}`}>
                  <time>{formatDate(visit.visit_date)}</time>
                  <span>{[visit.museum_name, visit.city].filter(Boolean).join(", ")}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
        <section>
          <h2>Il tuo archivio</h2>
          <ul className="counts">
            {registry.data?.kinds
              .filter((kind) => counts.by_kind[kind.name])
              .map((kind) => (
                <li key={kind.name}>
                  <Link to={`/esplora?kind=${kind.name}`}>
                    <strong>{counts.by_kind[kind.name]}</strong>{" "}
                    {(counts.by_kind[kind.name] === 1 ? kind.label : kind.label_plural).toLowerCase()}
                  </Link>
                </li>
              ))}
            <li>
              <strong>{counts.photos}</strong> foto
            </li>
          </ul>
        </section>
      </div>
    </>
  );
}
