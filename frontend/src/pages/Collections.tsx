// Collezioni personali: elenco e singola collezione.
import { ArrowLeft, X } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api/client";
import { useAction, useGet } from "../api/hooks";
import type { Collection, CollectionDetail, Item, Ref } from "../api/types";
import { EntityPicker } from "../components/EntityPicker";
import { EntityRow, Thumb } from "../components/entity";
import { Dialog, useConfirm } from "../components/feedback";
import { Empty, ErrorBox, Field, Loading } from "../components/ui";

export default function Collections() {
  const collections = useGet<{ items: Collection[] }>("/api/collections");
  const [creating, setCreating] = useState(false);
  const navigate = useNavigate();
  const create = useAction((body: CollectionForm) => api.post<CollectionDetail>("/api/collections", body), {
    done: "Collezione creata",
    onDone: (c) => navigate(`/collezioni/${c.id}`),
  });

  if (collections.isError) return <ErrorBox error={collections.error} />;
  if (!collections.data) return <Loading />;
  const items = collections.data.items;

  return (
    <>
      <div className="pagehead">
        <h1>Collezioni</h1>
        <button type="button" className="btn primary" onClick={() => setCreating(true)}>
          Nuova collezione
        </button>
      </div>
      {items.length === 0 && (
        <Empty title="Le collezioni raccolgono le opere secondo un tuo criterio: un tema, un colore, un viaggio." />
      )}
      <ul className="grid">
        {items.map((c) => (
          <li key={c.id} className="hung">
            <Link to={`/collezioni/${c.id}`}>
              <span className="canvas">
                <Thumb photoId={c.cover_photo_id} />
              </span>
              <span className="tag-label">
                <span className="title">{c.name}</span>
                <span>
                  {c.item_count} {c.item_count === 1 ? "voce" : "voci"}
                </span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
      {creating && (
        <CollectionDialog title="Nuova collezione" onClose={() => setCreating(false)} onSave={(b) => create.mutate(b)} />
      )}
    </>
  );
}

type CollectionForm = { name: string; description: string | null };

function CollectionDialog({ title, initial, onClose, onSave }: {
  title: string;
  initial?: CollectionForm;
  onClose: () => void;
  onSave: (body: CollectionForm) => void;
}) {
  const [name, setName] = useState(initial?.name ?? "");
  const [description, setDescription] = useState(initial?.description ?? "");
  return (
    <Dialog title={title} onClose={onClose}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (name.trim()) onSave({ name: name.trim(), description: description.trim() || null });
        }}
      >
        <Field label="Nome">
          <input required maxLength={255} value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field label="Descrizione (facoltativa)">
          <textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
        </Field>
        <div className="actions">
          <button className="btn primary">Salva</button>
        </div>
      </form>
    </Dialog>
  );
}

export function CollectionPage() {
  const id = Number(useParams().id);
  const collection = useGet<CollectionDetail>(`/api/collections/${id}`);
  const navigate = useNavigate();
  const confirm = useConfirm();
  const [editing, setEditing] = useState(false);
  const [picked, setPicked] = useState<Ref | null>(null);

  const update = useAction((body: CollectionForm) => api.patch(`/api/collections/${id}`, body), {
    done: "Collezione aggiornata",
    onDone: () => setEditing(false),
  });
  const remove = useAction(() => api.del(`/api/collections/${id}`), {
    done: "Collezione eliminata",
    forget: `/api/collections/${id}`,
    onDone: () => navigate("/collezioni", { replace: true }),
  });
  const add = useAction((entityId: number) => api.post(`/api/collections/${id}/items`, { entity_id: entityId }), {
    done: "Aggiunta alla collezione",
  });

  if (collection.isError) return <ErrorBox error={collection.error} />;
  if (!collection.data) return <Loading />;
  const c = collection.data;

  return (
    <div className="column wide">
      <Link to="/collezioni" className="back">
        <ArrowLeft size={16} /> Collezioni
      </Link>
      <div className="pagehead">
        <h1>{c.name}</h1>
        <div className="actions">
          <button type="button" className="btn secondary" onClick={() => setEditing(true)}>
            Modifica
          </button>
          <button
            type="button"
            className="btn danger"
            onClick={async () => {
              const yes = await confirm({
                title: `Eliminare la collezione «${c.name}»?`,
                text: "Le opere restano in archivio: si perde solo la raccolta.",
                action: "Elimina collezione",
                danger: true,
              });
              if (yes) remove.mutate();
            }}
          >
            Elimina
          </button>
        </div>
      </div>
      {c.description && <p className="prewrap">{c.description}</p>}
      <ul className="rows">
        {c.items.map((item) => (
          <CollectionRow key={item.id} collectionId={id} item={item} />
        ))}
      </ul>
      {c.items.length === 0 && <p className="muted">Questa collezione è ancora vuota.</p>}
      <EntityPicker
        label="Aggiungi un'opera o un'altra voce"
        kind={null}
        allowCreate={false}
        value={picked}
        exclude={c.items.map((i) => i.entity.id)}
        onChange={(ref) => {
          if (ref) add.mutate(ref.id);
          setPicked(null);
        }}
      />
      {editing && (
        <CollectionDialog
          title="Modifica la collezione"
          initial={c}
          onClose={() => setEditing(false)}
          onSave={(b) => update.mutate(b)}
        />
      )}
    </div>
  );
}

function CollectionRow({ collectionId, item }: { collectionId: number; item: Item }) {
  const url = `/api/collections/${collectionId}/items/${item.id}`;
  const remove = useAction(() => api.del(url), { done: "Tolta dalla collezione" });
  return (
    <EntityRow entity={item.entity} detail={<ItemNote url={url} note={item.note} />}>
      <button type="button" className="icon" aria-label={`Togli ${item.entity.name}`} onClick={() => remove.mutate()}>
        <X size={18} />
      </button>
    </EntityRow>
  );
}

/** La nota su un'opera dentro una collezione o una visita: si salva uscendo dal campo. */
export function ItemNote({ url, note }: { url: string; note: string | null }) {
  const [text, setText] = useState(note ?? "");
  const save = useAction(() => api.patch(url, { note: text.trim() || null }), { done: "Nota salvata" });
  return (
    <textarea
      className="itemnote"
      rows={1}
      aria-label="Nota"
      placeholder="Aggiungi una nota"
      value={text}
      onChange={(e) => setText(e.target.value)}
      onBlur={() => text.trim() !== (note ?? "") && save.mutate()}
    />
  );
}
