import { Camera, Download } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { api, photoUrl } from "../api/client";
import { useAction } from "../api/hooks";
import type { Photo } from "../api/types";
import { Dialog, useConfirm } from "./feedback";
import { Field } from "./ui";

type Target = { entity_id?: number; visit_id?: number };

export function PhotoManager({ photos, target }: { photos: Photo[]; target: Target }) {
  const input = useRef<HTMLInputElement>(null);
  const [openId, setOpenId] = useState<number | null>(null);
  const opened = photos.find((p) => p.id === openId);

  const upload = useAction(
    async (files: File[]) => {
      for (const [index, file] of files.entries()) {
        const form = new FormData();
        form.set("file", file);
        for (const [key, value] of Object.entries(target)) form.set(key, String(value));
        if (target.entity_id && photos.length === 0 && index === 0) form.set("is_primary", "true");
        await api.post("/api/photos", form);
      }
    },
    { done: "Foto salvate" },
  );

  return (
    <div className="photos">
      {photos.map((photo) => (
        <button
          key={photo.id}
          type="button"
          className="photo"
          onClick={() => setOpenId(photo.id)}
          aria-label={photo.caption ?? "Apri la foto"}
        >
          <img src={photoUrl(photo.id)} alt="" loading="lazy" />
        </button>
      ))}
      <button type="button" className="btn secondary" disabled={upload.isPending} onClick={() => input.current?.click()}>
        <Camera size={18} /> {upload.isPending ? "Carico…" : "Aggiungi foto"}
      </button>
      <input
        ref={input}
        type="file"
        accept="image/*"
        multiple
        hidden
        onChange={(e) => {
          const files = Array.from(e.target.files ?? []);
          if (files.length) upload.mutate(files);
          e.target.value = "";
        }}
      />
      {opened && <PhotoDialog key={opened.id} photo={opened} primary={!!target.entity_id} onClose={() => setOpenId(null)} />}
    </div>
  );
}

function PhotoDialog({ photo, primary, onClose }: { photo: Photo; primary: boolean; onClose: () => void }) {
  const confirm = useConfirm();
  const [form, setForm] = useState({
    caption: photo.caption ?? "",
    credit: photo.credit ?? "",
    license: photo.license ?? "",
  });
  const save = useAction((body: object) => api.patch(`/api/photos/${photo.id}`, body), { done: "Foto aggiornata" });
  const remove = useAction(() => api.del(`/api/photos/${photo.id}`), { done: "Foto eliminata", onDone: onClose });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate(form);
  };

  return (
    <Dialog title="Foto" onClose={onClose}>
      <img className="full" src={photoUrl(photo.id, "large")} alt={photo.caption ?? ""} />
      <form onSubmit={submit}>
        {(["caption", "credit", "license"] as const).map((key) => (
          <Field key={key} label={{ caption: "Didascalia", credit: "Autore della foto", license: "Licenza" }[key]}>
            <input value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
          </Field>
        ))}
        <div className="actions">
          <button className="btn primary">Salva</button>
          {primary && !photo.is_primary && (
            <button type="button" className="btn secondary" onClick={() => save.mutate({ is_primary: true })}>
              Usa come immagine principale
            </button>
          )}
          <a className="btn secondary" href={`/api/photos/${photo.id}/download`} download>
            <Download size={16} /> Originale
          </a>
          <button
            type="button"
            className="btn danger"
            onClick={async () => {
              if (await confirm({ title: "Eliminare la foto?", action: "Elimina foto", danger: true })) {
                remove.mutate();
              }
            }}
          >
            Elimina
          </button>
        </div>
      </form>
    </Dialog>
  );
}
