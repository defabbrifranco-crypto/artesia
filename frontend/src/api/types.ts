// Forme delle risposte di /api (vedi backend/artesia/services).

export type Ref = { id: number; name: string; kind: string };
export type Personal = { rating: number | null; favorite: boolean; seen_at: string | null };

export type EntityBrief = {
  id: number;
  kind: string;
  name: string;
  summary: string | null;
  date_label: string | null;
  date_start: number | null;
  date_end: number | null;
  refs: Record<string, Ref>;
  photo_id: number | null;
  photo_count: number;
  tags: string[];
  personal: Personal;
  snippet?: string | null;
};

export type EntityPageData = { items: EntityBrief[]; total: number; limit: number; offset: number };

export type FieldType = "text" | "longtext" | "url" | "year" | "number" | "select" | "ref" | "bool";

export type DetailField = {
  name: string;
  label: string;
  type: FieldType;
  value: unknown;
  ref: Ref | null;
  options: string[];
};

export type Photo = {
  id: number;
  caption: string | null;
  credit: string | null;
  license: string | null;
  is_primary: boolean;
  width: number;
  height: number;
  original_filename: string | null;
};

export type Note = { id: number; body: string; created_at: string };

export type Source = {
  id: number;
  title: string;
  author: string | null;
  publisher: string | null;
  year: number | null;
  url: string | null;
  accessed_at: string | null;
  source_type: string | null;
  catalog_id: string | null;
  reliability: string | null;
  license: string | null;
  notes: string | null;
};

export type Assertion = {
  id: number;
  field: string;
  value: string;
  status: string;
  reliability: string | null;
  note: string | null;
  source: Source | null;
};

export type RelationGroup = {
  type: string;
  direction: string;
  label: string;
  items: {
    relation_id: number;
    entity: EntityBrief;
    note: string | null;
    citation: { id: number; title: string } | null;
  }[];
};

export type EntityDetail = EntityBrief & {
  kind_label: string;
  sections: { key: string; label: string; fields: DetailField[] }[];
  photos: Photo[];
  relations: RelationGroup[];
  notes: Note[];
  assertions: Assertion[];
  visits: { id: number; museum_name: string; visit_date: string }[];
  collections: { id: number; name: string }[];
};

export type FieldDef = {
  name: string;
  label: string;
  type: FieldType;
  section: string;
  required?: boolean;
  options?: string[];
  ref_kind?: string | null;
  placeholder?: string;
};

export type KindDef = {
  name: string;
  label: string;
  label_plural: string;
  description: string;
  name_label: string;
  fields: FieldDef[];
};

export type RelationTypeDef = {
  name: string;
  label: string;
  source_kinds: string[] | null;
  target_kinds: string[] | null;
};

export type Registry = {
  sections: Record<string, string>;
  kinds: KindDef[];
  relation_types: RelationTypeDef[];
  assertion_statuses: Record<string, string>;
  reliability_levels: Record<string, string>;
  source_types: Record<string, string>;
};

export type Collection = {
  id: number;
  name: string;
  description: string | null;
  item_count: number;
  cover_photo_id: number | null;
};

export type Item = { id: number; entity: EntityBrief; note: string | null };
export type CollectionDetail = Collection & { items: Item[] };

export type Visit = {
  id: number;
  museum_id: number | null;
  museum_name: string;
  city: string | null;
  visit_date: string;
  notes: string | null;
  item_count: number;
  photo_id: number | null;
};

export type VisitDetail = Omit<Visit, "item_count" | "photo_id"> & {
  museum: EntityBrief | null;
  items: Item[];
  photos: Photo[];
  entries: Note[];
};

export type Timeline = {
  visits: (Visit & { items: { entity: EntityBrief; note: string | null }[] })[];
  seen: { entity: EntityBrief; seen_at: string }[];
};

export type Home = {
  latest_works: EntityBrief[];
  latest_visits: Visit[];
  counts: { entities: number; by_kind: Record<string, number>; photos: number; visits: number };
};

export type AuthState = { required: boolean; authenticated: boolean };

export type SystemInfo = {
  version: string;
  database: { path: string; size_bytes: number };
  photos: { count: number; size_bytes: number };
  server: { host: string; port: number; exposed_on_network: boolean };
};

export type Backup = { name: string; size_bytes: number; created_at: string };

export type ModuleStatus = { name: string; label: string; available: boolean; description: string; reason: string };

export type ImportReport = {
  dry_run: boolean;
  created: Record<string, number>;
  updated: Record<string, number>;
  skipped: Record<string, number>;
  warnings: { message: string }[];
  errors: { section: string; index: number; message: string }[];
};
