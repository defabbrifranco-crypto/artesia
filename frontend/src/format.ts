import type { EntityBrief } from "./api/types";

export function formatDate(iso: string): string {
  const date = new Date(iso.length === 10 ? `${iso}T12:00:00` : iso);
  return new Intl.DateTimeFormat("it-IT", { day: "numeric", month: "long", year: "numeric" }).format(date);
}

export function formatBytes(bytes: number): string {
  if (bytes >= 1e9) return `${(bytes / 1e9).toFixed(1)} GB`;
  if (bytes >= 1e6) return `${(bytes / 1e6).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1e3))} kB`;
}

/** La data di oggi (ora locale) nel formato dei campi data. */
export function today(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

export function dating(entity: EntityBrief): string {
  if (entity.date_label) return entity.date_label;
  const { date_start: start, date_end: end } = entity;
  if (start !== null && end !== null && start !== end) return `${start}–${end}`;
  return String(start ?? end ?? "");
}

export function subtitle(entity: EntityBrief): string {
  const place = entity.kind === "museum" ? entity.refs.place_id?.name : undefined;
  return [entity.refs.artist_id?.name, place, dating(entity)].filter(Boolean).join(", ");
}
