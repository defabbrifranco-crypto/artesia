// Come si mostra un'opera (o un'altra voce) in elenchi, griglie e sulla parete.
import { Heart, Image as ImageIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { photoUrl } from "../api/client";
import type { EntityBrief } from "../api/types";
import { subtitle } from "../format";

/** L'immagine intera, mai ritagliata; senza foto resta la cornice vuota. */
export function Thumb({ photoId, alt = "" }: { photoId: number | null; alt?: string }) {
  if (photoId === null) {
    return (
      <span className="noimage" aria-hidden="true">
        <ImageIcon size={28} strokeWidth={1.2} />
      </span>
    );
  }
  return <img src={photoUrl(photoId)} alt={alt} loading="lazy" />;
}

function Name({ entity }: { entity: EntityBrief }) {
  return <span className={entity.kind === "artwork" ? "title work" : "title"}>{entity.name}</span>;
}

/** Opera appesa alla parete con il suo cartellino (o in griglia sulle altre pagine). */
export function Hung({ entity, children }: { entity: EntityBrief; children?: ReactNode }) {
  return (
    <li className="hung">
      <Link to={`/scheda/${entity.id}`}>
        <span className="canvas">
          <Thumb photoId={entity.photo_id} />
        </span>
        <span className="tag-label">
          <Name entity={entity} />
          <span>{subtitle(entity)}</span>
          {entity.personal.favorite && <Heart className="fav" size={14} fill="currentColor" aria-label="Preferita" />}
        </span>
      </Link>
      {children}
    </li>
  );
}

export function EntityRow({ entity, detail, children }: {
  entity: EntityBrief;
  detail?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <li className="row">
      <Link to={`/scheda/${entity.id}`} className="row-thumb" tabIndex={-1} aria-hidden="true">
        <Thumb photoId={entity.photo_id} />
      </Link>
      <div className="row-body">
        <Link to={`/scheda/${entity.id}`}>
          <Name entity={entity} />
        </Link>
        <span className="muted">{subtitle(entity)}</span>
        {detail}
      </div>
      {children}
    </li>
  );
}
