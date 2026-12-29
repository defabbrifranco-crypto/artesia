import { Camera, Images, Pencil, Trash2, X } from "lucide-react";
import { useCallback, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import type { Work } from "../catalog/db";
import { catalogOf, forgetCard, sourceText, useCatalogs } from "../catalog/store";
import { ASSERTION_STATUS, KIND_LABELS, LONG_FIELDS, REF_FIELDS, SHORT_FIELDS } from "../labels";
import { cardName, formatDate, text, type Card, type Photo } from "../model";
import {
  addNote,
  addPhoto,
  blockedRemoval,
  coversByCard,
  documentCard,
  editCard,
  photosOf,
  removeCard,
  removeFromVisit,
  removeNote,
  removePhoto,
  setItemNote,
  setPersonal,
  useStore,
} from "../store";
import {
  ask,
  AutoText,
  BackButton,
  Favorite,
  FileButton,
  Hung,
  Stars,
  Suggest,
  Thumb,
  toast,
  useGoBack,
  useImageUrl,
  Viewer,
  working,
} from "../ui";
import { VisitList } from "./Home";
import { Missing } from "./Missing";
import { LensButton, Recognize } from "./Recognition";

export function CardPage() {
  const { uid = "" } = useParams();
  const [params] = useSearchParams();
  const state = useStore();
  const back = useGoBack("/opere");
  const [viewing, setViewing] = useState("");
  const [editing, setEditing] = useState(false);
  const closeViewer = useCallback(() => setViewing(""), []);
  const catalogs = useCatalogs();
  const card = state.cards.get(uid);
  if (!card) return <Missing what="Questa scheda non c'è più." />;

  const visitUid = params.get("visita") ?? "";
  const visit = state.visits.get(visitUid);
  const item = visit?.items.find((i) => i.entity_uid === uid);
  const artwork = card.kind === "artwork";
  const values = card.values;
  const photos = photosOf(state, (p) => p.entity_uid === uid);
  const viewed = photos.find((p) => p.uid === viewing);
  const covers = coversByCard(state);
  const linked = (field: string) => state.cards.get(text(values[field]));
  const artist = linked("artist_id");
  const museum = linked("museum_id");
  const works = [...state.cards.values()]
    .filter((c) => c.kind === "artwork" && (c.values.artist_id === uid || c.values.museum_id === uid))
    .sort((a, b) => cardName(a).localeCompare(cardName(b), "it"));
  const visits = [...state.visits.values()].filter(
    (v) => v.items.some((i) => i.entity_uid === uid) || v.museum_uid === uid,
  );
  const dates =
    text(values.date_label) || [values.date_start, values.date_end].map(text).filter(Boolean).join("–");
  const facts = SHORT_FIELDS.filter(
    ([key]) => text(values[key]) && !["technique", "dimensions", "date_start", "date_end"].includes(key),
  );
  const references = REF_FIELDS.flatMap(([key, label]) => {
    const target = linked(key);
    return target ? [{ key, label, target }] : [];
  });
  const blocked = blockedRemoval(card);
  // un'opera salvata senza titolo si può riconoscere anche dopo
  const catalog = artwork && card.untitled && card.origin === "phone" ? catalogOf(catalogs, text(values.museum_id)) : undefined;

  function accept(work: Work) {
    editCard(uid, { name: work.title, artist: work.artist || undefined });
    documentCard(uid, { date_label: work.date, bibliography: sourceText(work) });
    toast("Dati salvati.");
  }

  async function add(files: File[]) {
    await working("Salvo la foto…", async () => {
      for (const file of files) await addPhoto(file, { entity_uid: uid, visit_uid: visit ? visitUid : null });
      toast(files.length > 1 ? "Foto aggiunte." : "Foto aggiunta.");
    });
  }

  async function remove() {
    const yes = await ask({
      title: "Togliere la scheda dal telefono?",
      message:
        card!.origin === "pc"
          ? "Sul PC resta com'è; ricomparirà se carichi di nuovo l'archivio."
          : "Si cancellano anche le sue foto. Se l'hai già mandata al PC, lì resta.",
      confirm: "Elimina",
      danger: true,
    });
    if (yes) {
      back();
      await removeCard(uid);
      if (card!.kind === "museum") await forgetCard(uid);
    }
  }

  return (
    <>
      <header className="wall sheet">
        <BackButton fallback="/opere" />
        {photos.length ? (
          <>
            <Picture photo={photos[0]} onClick={() => setViewing(photos[0].uid)} />
            {photos.length > 1 ? (
              <div className="thumbs centered">
                {photos.slice(1).map((photo) => (
                  <Thumb key={photo.uid} photo={photo} onClick={() => setViewing(photo.uid)} />
                ))}
              </div>
            ) : null}
          </>
        ) : null}
      </header>

      <main>
        <section className="cartellino">
          {artwork ? null : <p className="kind">{KIND_LABELS[card.kind] ?? card.kind}</p>}
          <h1 className={artwork ? "work" : undefined}>{cardName(card)}</h1>
          {artist ? (
            <p className="author">
              <Link to={`/scheda/${artist.uid}`}>{cardName(artist)}</Link>
            </p>
          ) : null}
          {dates ? <p>{dates}</p> : null}
          {[values.technique, values.dimensions].map(text).filter(Boolean).map((line) => (
            <p key={line}>{line}</p>
          ))}
          {museum ? (
            <p>
              <Link to={`/scheda/${museum.uid}`}>{cardName(museum)}</Link>
              {text(museum.values.city) ? `, ${text(museum.values.city)}` : ""}
            </p>
          ) : null}
          {card.kind === "museum" && text(values.city) ? <p>{text(values.city)}</p> : null}

          <div className="personal">
            {artwork ? <Stars value={card.personal.rating} onChange={(rating) => setPersonal(uid, { rating })} /> : null}
            <Favorite value={card.personal.favorite} onChange={(favorite) => setPersonal(uid, { favorite })} />
            {artwork ? (
              <label className="seen">
                Vista dal vivo il
                <input
                  type="date"
                  value={card.personal.seen_at ?? ""}
                  onChange={(e) => setPersonal(uid, { seen_at: e.target.value || null })}
                />
              </label>
            ) : null}
          </div>
        </section>

        <div className="actions">
          <FileButton capture onFiles={add}>
            <Camera size={20} aria-hidden /> Aggiungi una foto
          </FileButton>
          <FileButton className="btn quiet" multiple onFiles={add}>
            <Images size={20} aria-hidden /> Dalla galleria
          </FileButton>
          {artwork && photos.length ? <LensButton photo={photos[0].uid} /> : null}
        </div>

        {catalog?.ready && photos.length ? <Recognize qid={catalog.qid} photo={photos[0].uid} onAccept={accept} /> : null}

        {visit && item ? (
          <section>
            <AutoText
              label={`In questa visita: ${visit.museum_name}`}
              value={item.note ?? ""}
              onSave={(note) => setItemNote(visitUid, uid, note)}
              placeholder="Sala, impressioni, un dettaglio da ricordare…"
              rows={3}
            />
            <button
              type="button"
              className="btn danger"
              onClick={async () => {
                if (await ask({ title: "Togliere l'opera da questa visita?", message: "La scheda e le foto restano.", confirm: "Togli" })) {
                  back();
                  removeFromVisit(visitUid, uid);
                }
              }}
            >
              <X size={20} aria-hidden /> Togli da questa visita
            </button>
          </section>
        ) : null}

        <Notes card={card} />

        {LONG_FIELDS.filter(([key]) => text(values[key])).map(([key, label]) => (
          <section key={key} className="reading">
            <h2>{label}</h2>
            <p>{text(values[key])}</p>
          </section>
        ))}

        {facts.length || references.length ? (
          <section>
            <h2>Dati</h2>
            <dl>
              {facts.map(([key, label]) => (
                <div key={key}>
                  <dt>{label}</dt>
                  <dd>
                    {key === "website" ? (
                      <a href={text(values[key])} target="_blank" rel="noreferrer">
                        {text(values[key])}
                      </a>
                    ) : (
                      text(values[key])
                    )}
                  </dd>
                </div>
              ))}
              {references.map(({ key, label, target }) => (
                <div key={key}>
                  <dt>{label}</dt>
                  <dd>
                    <Link to={`/scheda/${target.uid}`}>{cardName(target)}</Link>
                  </dd>
                </div>
              ))}
            </dl>
          </section>
        ) : null}

        {card.assertions?.length ? (
          <section>
            <h2>Informazioni con la loro fonte</h2>
            <ul className="assertions">
              {card.assertions.map((a, i) => (
                <li key={i}>
                  <p>
                    <strong>{a.field}:</strong> {a.value}
                  </p>
                  <small>{[ASSERTION_STATUS[a.status] ?? a.status, a.source].filter(Boolean).join(". ")}</small>
                </li>
              ))}
            </ul>
          </section>
        ) : null}

        {works.length ? (
          <section>
            <h2>Opere</h2>
            <ul className="grid">
              {works.map((work) => (
                <Hung
                  key={work.uid}
                  to={`/scheda/${work.uid}`}
                  photo={covers.get(work.uid)}
                  title={cardName(work)}
                  sub={card.kind === "museum" ? text(state.cards.get(text(work.values.artist_id))?.values.name) : undefined}
                />
              ))}
            </ul>
          </section>
        ) : null}

        {visits.length ? (
          <section>
            <h2>{visits.length === 1 ? "Nella visita" : "Nelle visite"}</h2>
            <VisitList visits={visits} />
          </section>
        ) : null}

        <section className="manage">
          {card.origin === "phone" ? (
            editing ? (
              <EditCard card={card} onDone={() => setEditing(false)} />
            ) : (
              <button type="button" className="btn secondary" onClick={() => setEditing(true)}>
                <Pencil size={20} aria-hidden /> Correggi i dati
              </button>
            )
          ) : (
            <p className="hint">Titolo, autore e gli altri dati di questa scheda si correggono sul PC.</p>
          )}
          {blocked ? null : (
            <button type="button" className="btn danger" onClick={remove}>
              <Trash2 size={20} aria-hidden /> {card.origin === "pc" ? "Togli dal telefono" : "Elimina la scheda"}
            </button>
          )}
        </section>
      </main>

      {viewed ? (
        <Viewer photo={viewed} onClose={closeViewer}>
          <button
            type="button"
            className="btn onwall-quiet"
            onClick={async () => {
              const message = viewed.origin === "pc" ? "Sul PC resta." : undefined;
              if (await ask({ title: "Cancellare questa foto dal telefono?", message, confirm: "Cancella", danger: true })) {
                setViewing("");
                await removePhoto(viewed.uid);
              }
            }}
          >
            Cancella la foto
          </button>
        </Viewer>
      ) : null}
    </>
  );
}

/** La foto principale, grande e intera, con la cornice. */
function Picture({ photo, onClick }: { photo: Photo; onClick: () => void }) {
  const url = useImageUrl("large", photo.uid);
  return (
    <button type="button" className="picture" onClick={onClick} aria-label="Ingrandisci la foto">
      {url ? <img src={url} alt={photo.caption ?? ""} /> : null}
    </button>
  );
}

function Notes({ card }: { card: Card }) {
  const [draft, setDraft] = useState("");
  return (
    <section>
      <h2>I miei appunti</h2>
      {card.notes.map((note, i) => (
        <blockquote key={note.created_at + i}>
          {note.body}
          <footer>
            {formatDate(note.created_at)}
            {note.local ? (
              <button
                type="button"
                className="btn danger"
                onClick={async () => {
                  if (await ask({ title: "Cancellare questo appunto?", confirm: "Cancella", danger: true })) {
                    removeNote(card.uid, i);
                  }
                }}
              >
                Cancella
              </button>
            ) : null}
          </footer>
        </blockquote>
      ))}
      <form
        onSubmit={(event) => {
          event.preventDefault();
          addNote(card.uid, draft);
          setDraft("");
        }}
      >
        <label className="field">
          <span>Nuovo appunto</span>
          <textarea rows={3} value={draft} onChange={(e) => setDraft(e.target.value)} />
        </label>
        <button type="submit" className="btn secondary" disabled={!draft.trim()}>
          Aggiungi l'appunto
        </button>
      </form>
    </section>
  );
}

function EditCard({ card, onDone }: { card: Card; onDone: () => void }) {
  const state = useStore();
  const artwork = card.kind === "artwork";
  const [name, setName] = useState(card.untitled ? "" : cardName(card));
  const [artist, setArtist] = useState(text(state.cards.get(text(card.values.artist_id))?.values.name));
  const [date, setDate] = useState(text(card.values.date_label));
  const [technique, setTechnique] = useState(text(card.values.technique));
  const [city, setCity] = useState(text(card.values.city));
  const artists = [...state.cards.values()]
    .filter((c) => c.kind === "artist")
    .map((c) => ({ id: c.uid, label: cardName(c) }));
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        editCard(card.uid, {
          name,
          ...(artwork ? { artist, date_label: date, technique } : {}),
          ...(card.kind === "museum" ? { city } : {}),
        });
        toast("Dati salvati.");
        onDone();
      }}
    >
      <label className="field">
        <span>{artwork ? "Titolo" : "Nome"}</span>
        <input value={name} onChange={(e) => setName(e.target.value)} autoCapitalize={artwork ? "sentences" : "words"} />
      </label>
      {artwork ? (
        <>
          <Suggest label="Autore" value={artist} onChange={setArtist} options={artists} capitalize="words" />
          <label className="field">
            <span>Data dell'opera</span>
            <input value={date} onChange={(e) => setDate(e.target.value)} placeholder="1508 circa" />
          </label>
          <label className="field">
            <span>Tecnica</span>
            <input value={technique} onChange={(e) => setTechnique(e.target.value)} placeholder="olio su tela" />
          </label>
        </>
      ) : null}
      {card.kind === "museum" ? (
        <label className="field">
          <span>Città</span>
          <input value={city} onChange={(e) => setCity(e.target.value)} autoCapitalize="words" />
        </label>
      ) : null}
      <div className="actions">
        <button type="submit" className="btn primary">
          Salva
        </button>
        <button type="button" className="btn quiet" onClick={onDone}>
          Annulla
        </button>
      </div>
    </form>
  );
}
