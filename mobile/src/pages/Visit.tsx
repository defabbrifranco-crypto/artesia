import { Camera, Images, Pencil, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import type { Work } from "../catalog/db";
import { catalogOf, sourceText, useCatalogs } from "../catalog/store";
import { cardName, formatDate, nameKey, text } from "../model";
import { read, write } from "../prefs";
import {
  addPhoto,
  addWork,
  coversByCard,
  documentCard,
  editVisitData,
  getState,
  photosOf,
  removePhoto,
  removeVisit,
  setVisitNotes,
  useStore,
} from "../store";
import {
  ask,
  AutoText,
  BackButton,
  busy,
  FileButton,
  Framed,
  Hung,
  Stars,
  Suggest,
  Thumb,
  toast,
  TopBar,
  useGoBack,
  Viewer,
  working,
} from "../ui";
import { Missing } from "./Missing";
import { CatalogStatus, LensButton, Recognize } from "./Recognition";

export function VisitPage() {
  const { uid = "" } = useParams();
  const state = useStore();
  const navigate = useNavigate();
  const back = useGoBack("/");
  const [viewing, setViewing] = useState("");
  const closeViewer = useCallback(() => setViewing(""), []);
  const visit = state.visits.get(uid);
  if (!visit) return <Missing what="Questa visita non c'è più." />;

  const covers = coversByCard(state);
  const works = visit.items.flatMap((item) => {
    const card = state.cards.get(item.entity_uid);
    return card ? [{ item, card }] : [];
  });
  const others = photosOf(state, (p) => p.visit_uid === uid && !p.entity_uid);
  const viewed = others.find((p) => p.uid === viewing);

  async function capture(files: File[]) {
    await working("Salvo la foto…", async () => {
      const saved: string[] = [];
      for (const [i, file] of files.entries()) {
        if (files.length > 1) busy(`Salvo le foto: ${i + 1} di ${files.length}`);
        saved.push(await addPhoto(file, { visit_uid: uid }));
      }
      if (saved.length === 1) navigate(`/visita/${uid}/opera?foto=${saved[0]}`);
      else toast("Foto salvate. Toccane una per dire di quale opera si tratta.");
    });
  }

  return (
    <>
      <header className="wall">
        <BackButton />
        <h1>{visit.museum_name}</h1>
        <p>{[visit.city, formatDate(visit.visit_date)].filter(Boolean).join(", ")}</p>
        {works.length ? (
          <ul className="hanging">
            {works.map(({ item, card }) => (
              <Hung
                key={card.uid}
                to={`/scheda/${card.uid}?visita=${uid}`}
                photo={photosOf(state, (p) => p.entity_uid === card.uid && p.visit_uid === uid)[0] ?? covers.get(card.uid)}
                title={cardName(card)}
                sub={text(state.cards.get(text(card.values.artist_id))?.values.name) || item.note || undefined}
              />
            ))}
          </ul>
        ) : (
          <p className="wall-hint">Le opere che aggiungi compaiono qui.</p>
        )}
      </header>

      <main className="with-bar">
        <CatalogStatus visit={uid} card={visit.museum_uid ?? uid} />

        {others.length ? (
          <section>
            <h2>Altre foto</h2>
            <p className="hint">Toccane una per dire di quale opera si tratta.</p>
            <div className="thumbs">
              {others.map((photo) => (
                <Thumb key={photo.uid} photo={photo} onClick={() => setViewing(photo.uid)} />
              ))}
            </div>
          </section>
        ) : null}

        <section>
          <AutoText
            label="Appunti sulla visita"
            value={visit.notes ?? ""}
            onSave={(notes) => setVisitNotes(uid, notes)}
            placeholder="Com'è andata, che cosa rivedresti…"
          />
          {visit.entries?.map((entry) => (
            <blockquote key={entry.created_at + entry.body}>
              {entry.body}
              <footer>{formatDate(entry.created_at)}</footer>
            </blockquote>
          ))}
        </section>

        <details>
          <summary>Modifica museo, città e data</summary>
          <VisitData key={`${visit.museum_name}|${visit.city}|${visit.visit_date}`} uid={uid} />
          <button
            type="button"
            className="btn danger"
            onClick={async () => {
              const yes = await ask({
                title: "Eliminare la visita dal telefono?",
                message:
                  "Le opere e le loro foto restano; le altre foto della visita si cancellano. Se l'hai già mandata al PC, lì resta.",
                confirm: "Elimina la visita",
                danger: true,
              });
              if (yes) {
                back();
                await removeVisit(uid);
              }
            }}
          >
            <Trash2 size={20} aria-hidden /> Elimina la visita
          </button>
        </details>
      </main>

      <nav className="capture" aria-label="Aggiungi un'opera">
        <FileButton className="btn primary shutter" capture onFiles={capture}>
          <Camera size={24} aria-hidden /> Fotografa un'opera
        </FileButton>
        <FileButton className="btn tool" multiple onFiles={capture}>
          <Images size={22} aria-hidden /> Galleria
        </FileButton>
        <Link className="btn tool" to={`/visita/${uid}/opera`}>
          <Pencil size={22} aria-hidden /> Senza foto
        </Link>
      </nav>

      {viewed ? (
        <Viewer photo={viewed} onClose={closeViewer}>
          <button
            type="button"
            className="btn onwall"
            onClick={() => {
              setViewing("");
              navigate(`/visita/${uid}/opera?foto=${viewed.uid}`);
            }}
          >
            È un'opera
          </button>
          <button
            type="button"
            className="btn onwall-quiet"
            onClick={async () => {
              if (await ask({ title: "Cancellare questa foto?", confirm: "Cancella", danger: true })) {
                setViewing("");
                await removePhoto(viewed.uid);
              }
            }}
          >
            Cancella
          </button>
        </Viewer>
      ) : null}
    </>
  );
}

function VisitData({ uid }: { uid: string }) {
  const visit = getState().visits.get(uid)!;
  const state = useStore();
  const [museum, setMuseum] = useState(visit.museum_name);
  const [city, setCity] = useState(visit.city ?? "");
  const [date, setDate] = useState(visit.visit_date);
  const museums = [...state.cards.values()]
    .filter((c) => c.kind === "museum")
    .map((c) => ({ id: c.uid, label: text(c.values.name), detail: text(c.values.city) }));
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (!nameKey(museum)) {
          toast("Scrivi il nome del museo.");
          return;
        }
        editVisitData(uid, { museum_name: museum, city, visit_date: date });
        toast("Dati della visita salvati.");
      }}
    >
      <Suggest
        label="Museo"
        value={museum}
        onChange={setMuseum}
        options={museums}
        onPick={(o) => setCity(o.detail ?? "")}
        capitalize="words"
      />
      <label className="field">
        <span>Città</span>
        <input value={city} onChange={(e) => setCity(e.target.value)} autoCapitalize="words" />
      </label>
      <label className="field">
        <span>Data</span>
        <input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
      </label>
      <button type="submit" className="btn secondary">
        Salva i dati
      </button>
    </form>
  );
}

interface Draft {
  from: string;
  title: string;
  artist: string;
  note: string;
  rating: number | null;
  existing: string;
  photos: string[];
  /** opera proposta dal riconoscimento e confermata */
  match?: Pick<Work, "qid" | "date" | "page" | "license" | "credit" | "consulted">;
}

export function AddWork() {
  const { uid = "" } = useParams();
  const [params] = useSearchParams();
  const state = useStore();
  const back = useGoBack(`/visita/${uid}`);
  const from = `${uid}:${params.get("foto") ?? ""}`;
  const catalogs = useCatalogs();
  // la bozza sopravvive anche se Android chiude l'app mentre la fotocamera è aperta
  const [draft, setDraft] = useState<Draft>(() => {
    const kept = read<Draft | null>("draft", null);
    if (kept?.from === from) return kept;
    const photos = (params.get("foto") ?? "").split(",").filter(Boolean);
    return { from, title: "", artist: "", note: "", rating: null, existing: "", photos };
  });
  const change = (patch: Partial<Draft>) => setDraft((d) => ({ ...d, ...patch }));
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    if (!saving) write("draft", draft);
  }, [draft, saving]);

  const visit = state.visits.get(uid);
  if (!visit) return <Missing what="Questa visita non c'è più." />;
  const photos = draft.photos.flatMap((id) => state.photos.get(id) ?? []);
  const picked = draft.existing ? state.cards.get(draft.existing) : undefined;
  const catalog = catalogOf(catalogs, visit.museum_uid ?? uid);
  // si cerca di riconoscere finché chi guarda non ha detto lui di che opera si tratta
  const recognizing = Boolean(catalog?.ready && photos.length && !picked && !draft.match && !draft.title.trim());

  function accept(work: Work) {
    const { qid, date, page, license, credit, consulted } = work;
    change({ title: work.title, artist: work.artist, match: { qid, date, page, license, credit, consulted } });
  }
  const nameOf = (id: unknown) => text(state.cards.get(text(id))?.values.name);
  const artworks = [...state.cards.values()]
    .filter((c) => c.kind === "artwork" && !c.untitled)
    .map((c) => ({ id: c.uid, label: cardName(c), detail: nameOf(c.values.artist_id) }));
  const artists = [...state.cards.values()]
    .filter((c) => c.kind === "artist")
    .map((c) => ({ id: c.uid, label: cardName(c) }));

  async function addMore(files: File[]) {
    await working("Salvo la foto…", async () => {
      for (const file of files) {
        const id = await addPhoto(file, { visit_uid: uid });
        setDraft((d) => ({ ...d, photos: [...d.photos, id] }));
      }
    });
  }

  async function save() {
    if (!picked && !nameKey(draft.title) && !photos.length) {
      toast("Scrivi il titolo, oppure aggiungi una foto.");
      return;
    }
    setSaving(true);
    const done = await working("Salvo l'opera…", () =>
      addWork(uid, {
        title: draft.title,
        artist: draft.artist,
        note: draft.note,
        rating: draft.rating,
        existing: picked?.uid,
        photoUids: draft.photos,
      }),
    );
    if (done) {
      if (draft.match && !picked) {
        documentCard(done, { date_label: draft.match.date, bibliography: sourceText(draft.match) });
      }
      write("draft", null);
      back();
    } else setSaving(false);
  }

  return (
    <>
      <TopBar title="Aggiungi un'opera" />
      <main>
        {photos.length ? (
          <div className="preview">
            {photos.map((photo) => (
              <Framed key={photo.uid} photo={photo} />
            ))}
          </div>
        ) : null}
        {recognizing ? <Recognize qid={catalog!.qid} photo={photos[0].uid} onAccept={accept} /> : null}
        {photos.length && !picked ? <LensButton photo={photos[0].uid} /> : null}
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void save();
          }}
        >
          {picked ? (
            <div className="picked">
              <p>
                Già in archivio: <strong className="work">{cardName(picked)}</strong>
                {nameOf(picked.values.artist_id) ? `, ${nameOf(picked.values.artist_id)}` : ""}
              </p>
              <button type="button" className="btn quiet" onClick={() => change({ existing: "", title: "", artist: "" })}>
                Non è questa
              </button>
            </div>
          ) : (
            <>
              {draft.match ? (
                <div className="picked">
                  <p>Titolo e autore vengono dal catalogo del museo.</p>
                  <button type="button" className="btn quiet" onClick={() => change({ title: "", artist: "", match: undefined })}>
                    Non è questa
                  </button>
                </div>
              ) : null}
              <Suggest
                label="Titolo (se lo sai)"
                value={draft.title}
                onChange={(title) => change({ title, match: undefined })}
                options={artworks}
                onPick={(o) => change({ existing: o.id, title: o.label, artist: o.detail ?? "", match: undefined })}
              />
              <Suggest
                label="Autore"
                value={draft.artist}
                onChange={(artist) => change({ artist })}
                options={artists}
                capitalize="words"
              />
            </>
          )}
          <label className="field">
            <span>Un appunto</span>
            <textarea rows={3} value={draft.note} onChange={(e) => change({ note: e.target.value })} />
          </label>
          <div className="field">
            <span>Voto</span>
            <Stars value={draft.rating} onChange={(rating) => change({ rating })} />
          </div>
          <FileButton capture onFiles={addMore}>
            <Camera size={20} aria-hidden /> {photos.length ? "Altra foto, per esempio il cartellino" : "Scatta una foto"}
          </FileButton>
          <div className="stack">
            <button type="submit" className="btn primary big">
              Salva l'opera
            </button>
            {photos.length ? (
              <button
                type="button"
                className="btn quiet"
                onClick={() => {
                  write("draft", null);
                  back();
                }}
              >
                Non è un'opera: lascia la foto nella visita
              </button>
            ) : null}
          </div>
        </form>
        <p className="hint">Il titolo si può scrivere anche dopo, dalla scheda dell'opera.</p>
      </main>
    </>
  );
}
