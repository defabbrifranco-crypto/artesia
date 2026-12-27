// Diario museale: le visite e la cronologia delle opere incontrate.
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import { useAction, useGet } from "../api/hooks";
import type { Ref, Timeline, Visit, VisitDetail } from "../api/types";
import { EntityPicker } from "../components/EntityPicker";
import { EntityRow, Thumb } from "../components/entity";
import { Dialog } from "../components/feedback";
import { Empty, ErrorBox, Field, Loading } from "../components/ui";
import { formatDate, today } from "../format";

export default function Diary() {
  const [params, setParams] = useSearchParams();
  const timeline = params.get("vista") === "cronologia";
  const creating = params.get("nuova") === "1";
  const toggle = (key: string, value: string | null) =>
    setParams(value ? { [key]: value } : {}, { replace: true });

  return (
    <div className="column wide">
      <div className="pagehead">
        <h1>Diario museale</h1>
        <button type="button" className="btn primary" onClick={() => toggle("nuova", "1")}>
          Nuova visita
        </button>
      </div>
      <div className="tabs" role="group" aria-label="Vista">
        <button type="button" aria-pressed={!timeline} onClick={() => toggle("vista", null)}>
          Visite
        </button>
        <button type="button" aria-pressed={timeline} onClick={() => toggle("vista", "cronologia")}>
          Cronologia
        </button>
      </div>
      {timeline ? <TimelineView /> : <Visits />}
      {creating && <VisitDialog title="Nuova visita" onClose={() => toggle("nuova", null)} />}
    </div>
  );
}

function Visits() {
  const visits = useGet<{ items: Visit[] }>("/api/visits");
  if (visits.isError) return <ErrorBox error={visits.error} />;
  if (!visits.data) return <Loading />;
  if (visits.data.items.length === 0) {
    return <Empty title="Dopo la prossima visita a un museo, annota qui cosa hai visto." />;
  }
  return (
    <ul className="rows">
      {visits.data.items.map((visit) => (
        <li key={visit.id} className="row">
          <Link to={`/diario/${visit.id}`} className="row-thumb" tabIndex={-1} aria-hidden="true">
            <Thumb photoId={visit.photo_id} />
          </Link>
          <div className="row-body">
            <Link to={`/diario/${visit.id}`}>
              <span className="title">{visit.museum_name}</span>
            </Link>
            <span>{[formatDate(visit.visit_date), visit.city].filter(Boolean).join(", ")}</span>
            <span className="muted">
              {visit.item_count} {visit.item_count === 1 ? "opera" : "opere"}
            </span>
          </div>
        </li>
      ))}
    </ul>
  );
}

function TimelineView() {
  const data = useGet<Timeline>("/api/timeline");
  if (data.isError) return <ErrorBox error={data.error} />;
  if (!data.data) return <Loading />;
  const { visits, seen } = data.data;
  if (visits.length === 0 && seen.length === 0) {
    return <Empty title="Qui compariranno le opere che hai visto dal vivo, in ordine di data." />;
  }
  return (
    <>
      <ol className="timeline">
        {visits.map((visit) => (
          <li key={visit.id}>
            <h2>
              <time>{formatDate(visit.visit_date)}</time>
            </h2>
            <p>
              <Link to={`/diario/${visit.id}`}>{visit.museum_name}</Link>
            </p>
            <ul className="rows">
              {visit.items.map((item) => (
                <EntityRow key={item.entity.id} entity={item.entity} detail={item.note && <span>{item.note}</span>} />
              ))}
            </ul>
          </li>
        ))}
      </ol>
      {seen.length > 0 && (
        <section>
          <h2>Viste fuori da una visita registrata</h2>
          <ul className="rows">
            {seen.map((s) => (
              <EntityRow key={s.entity.id} entity={s.entity} detail={<span>{formatDate(s.seen_at)}</span>} />
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

export function VisitDialog({ title, visit, onClose }: {
  title: string;
  visit?: VisitDetail;
  onClose: () => void;
}) {
  const navigate = useNavigate();
  const [museum, setMuseum] = useState<Ref | null>(
    visit?.museum_id ? { id: visit.museum_id, name: visit.museum_name, kind: "museum" } : null,
  );
  const [other, setOther] = useState(visit && !visit.museum_id ? visit.museum_name : "");
  const [city, setCity] = useState(visit?.city ?? "");
  const [date, setDate] = useState(visit?.visit_date ?? today());
  const [notes, setNotes] = useState(visit?.notes ?? "");

  const save = useAction(
    () => {
      const body = {
        museum_id: museum?.id ?? null,
        museum_name: museum ? null : other.trim() || null,
        city: city.trim() || null,
        visit_date: date,
        notes: notes.trim() || null,
      };
      return visit
        ? api.patch<VisitDetail>(`/api/visits/${visit.id}`, body)
        : api.post<VisitDetail>("/api/visits", body);
    },
    {
      done: "Visita salvata",
      onDone: (saved) => {
        if (visit) onClose();
        else navigate(`/diario/${saved.id}`);
      },
    },
  );

  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };

  return (
    <Dialog title={title} onClose={onClose}>
      <form onSubmit={submit}>
        <EntityPicker label="Museo (dall'archivio o da aggiungere)" kind="museum" value={museum} onChange={setMuseum} />
        {!museum && (
          <Field label="Oppure scrivi il nome del luogo" hint="Per una mostra o un posto che non vuoi in archivio">
            <input value={other} onChange={(e) => setOther(e.target.value)} />
          </Field>
        )}
        <div className="columns">
          <Field label="Data">
            <input type="date" required value={date} onChange={(e) => setDate(e.target.value)} />
          </Field>
          <Field label="Città">
            <input maxLength={120} value={city} onChange={(e) => setCity(e.target.value)} />
          </Field>
        </div>
        <Field label="Impressioni (facoltative)">
          <textarea rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} />
        </Field>
        <div className="actions">
          <button className="btn primary" disabled={save.isPending || (!museum && !other.trim())}>
            Salva visita
          </button>
        </div>
      </form>
    </Dialog>
  );
}
