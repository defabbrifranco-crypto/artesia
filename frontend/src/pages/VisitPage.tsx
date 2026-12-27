// Una visita: le opere incontrate, le foto scattate, gli appunti.
import { ArrowLeft, X } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api/client";
import { useAction, useGet } from "../api/hooks";
import type { Item, Ref, VisitDetail } from "../api/types";
import { EntityPicker } from "../components/EntityPicker";
import { EntityRow } from "../components/entity";
import { useConfirm } from "../components/feedback";
import { PhotoManager } from "../components/PhotoManager";
import { Notes } from "../components/sections";
import { ErrorBox, Loading } from "../components/ui";
import { formatDate } from "../format";
import { ItemNote } from "./Collections";
import { VisitDialog } from "./Diary";

export default function VisitPage() {
  const id = Number(useParams().id);
  const visit = useGet<VisitDetail>(`/api/visits/${id}`);
  const navigate = useNavigate();
  const confirm = useConfirm();
  const [editing, setEditing] = useState(false);
  const [picked, setPicked] = useState<Ref | null>(null);

  const remove = useAction(() => api.del(`/api/visits/${id}`), {
    done: "Visita eliminata",
    forget: `/api/visits/${id}`,
    onDone: () => navigate("/diario", { replace: true }),
  });
  const add = useAction((entityId: number) => api.post(`/api/visits/${id}/items`, { entity_id: entityId }), {
    done: "Opera aggiunta alla visita",
  });

  if (visit.isError) return <ErrorBox error={visit.error} />;
  if (!visit.data) return <Loading />;
  const v = visit.data;

  return (
    <div className="column wide">
      <Link to="/diario" className="back">
        <ArrowLeft size={16} /> Diario
      </Link>
      <div className="pagehead">
        <div>
          <h1>{v.museum_name}</h1>
          <p>
            {[formatDate(v.visit_date), v.city].filter(Boolean).join(", ")}
            {v.museum && (
              <>
                {". "}
                <Link to={`/scheda/${v.museum.id}`}>Scheda del museo</Link>
              </>
            )}
          </p>
        </div>
        <div className="actions">
          <button type="button" className="btn secondary" onClick={() => setEditing(true)}>
            Modifica
          </button>
          <button
            type="button"
            className="btn danger"
            onClick={async () => {
              const yes = await confirm({
                title: "Eliminare la visita?",
                text: "Spariscono anche le foto e gli appunti di questa visita. Le schede delle opere restano.",
                action: "Elimina visita",
                danger: true,
              });
              if (yes) remove.mutate();
            }}
          >
            Elimina
          </button>
        </div>
      </div>
      {v.notes && <p className="summary prewrap">{v.notes}</p>}

      <section>
        <h2>Opere incontrate</h2>
        <ul className="rows">
          {v.items.map((item) => (
            <VisitRow key={item.id} visitId={id} item={item} />
          ))}
        </ul>
        <EntityPicker
          label="Aggiungi un'opera vista"
          kind="artwork"
          value={picked}
          createData={v.museum_id ? { museum_id: v.museum_id } : undefined}
          exclude={v.items.map((i) => i.entity.id)}
          placeholder="Titolo dell'opera"
          onChange={(ref) => {
            if (ref) add.mutate(ref.id);
            setPicked(null);
          }}
        />
      </section>

      <section>
        <h2>Foto della visita</h2>
        <PhotoManager photos={v.photos} target={{ visit_id: id }} />
      </section>

      <Notes notes={v.entries} addUrl={`/api/visits/${id}/notes`} />

      {editing && <VisitDialog title="Modifica la visita" visit={v} onClose={() => setEditing(false)} />}
    </div>
  );
}

function VisitRow({ visitId, item }: { visitId: number; item: Item }) {
  const url = `/api/visits/${visitId}/items/${item.id}`;
  const remove = useAction(() => api.del(url), { done: "Tolta dalla visita" });
  return (
    <EntityRow entity={item.entity} detail={<ItemNote url={url} note={item.note} />}>
      <button type="button" className="icon" aria-label={`Togli ${item.entity.name}`} onClick={() => remove.mutate()}>
        <X size={18} />
      </button>
    </EntityRow>
  );
}
