// Elenco delle API, ricavato dalla descrizione OpenAPI del backend.
import { ArrowLeft } from "lucide-react";
import { Link } from "react-router-dom";
import { useGet } from "../api/hooks";
import { ErrorBox, Loading } from "../components/ui";

type OpenApi = {
  info: { version: string };
  paths: Record<string, Record<string, { summary?: string; tags?: string[] }>>;
};

export default function ApiPage() {
  const spec = useGet<OpenApi>("/api/openapi.json");
  if (spec.isError) return <ErrorBox error={spec.error} />;
  if (!spec.data) return <Loading />;

  const groups = new Map<string, { method: string; path: string; summary: string }[]>();
  for (const [path, methods] of Object.entries(spec.data.paths)) {
    for (const [method, operation] of Object.entries(methods)) {
      const tag = operation.tags?.[0] ?? "altro";
      if (!groups.has(tag)) groups.set(tag, []);
      groups.get(tag)!.push({ method: method.toUpperCase(), path, summary: operation.summary ?? "" });
    }
  }

  return (
    <div className="column wide">
      <Link to="/impostazioni" className="back">
        <ArrowLeft size={16} /> Impostazioni
      </Link>
      <h1>API di ARTESIA</h1>
      <p>
        Sono gli indirizzi che l'interfaccia usa per leggere e scrivere i dati, su questo computer. La descrizione
        completa è in <a href="/api/openapi.json">openapi.json</a>.
      </p>
      {[...groups].map(([tag, operations]) => (
        <section key={tag}>
          <h2>{tag}</h2>
          <ul className="plain endpoints">
            {operations.map((op) => (
              <li key={op.method + op.path}>
                <code>
                  {op.method} {op.path}
                </code>
                <span>{op.summary}</span>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
