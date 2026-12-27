import { Star } from "lucide-react";
import type { ReactNode } from "react";

export function Loading() {
  return <p className="muted loading">Caricamento…</p>;
}

export function ErrorBox({ error }: { error: Error }) {
  return (
    <p className="errorbox" role="alert">
      {error.message}
    </p>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <p>{title}</p>
      {children}
    </div>
  );
}

export function Field({ label, hint, error, children }: {
  label: string;
  hint?: string;
  error?: string;
  children: ReactNode;
}) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
      {hint && <small>{hint}</small>}
      {error && <small className="error">{error}</small>}
    </label>
  );
}

export function Stars({ value, onChange }: { value: number | null; onChange: (value: number | null) => void }) {
  return (
    <span className="stars" role="group" aria-label="Valutazione">
      {[1, 2, 3, 4, 5].map((n) => (
        <button
          key={n}
          type="button"
          className="icon"
          aria-label={`${n} su 5`}
          aria-pressed={value === n}
          onClick={() => onChange(value === n ? null : n)}
        >
          <Star size={20} fill={value !== null && n <= value ? "currentColor" : "none"} />
        </button>
      ))}
    </span>
  );
}
