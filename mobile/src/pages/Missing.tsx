import { Link } from "react-router-dom";
import { TopBar } from "../ui";

export function Missing({ what }: { what: string }) {
  return (
    <>
      <TopBar title="Non trovata" />
      <main className="empty">
        <p>{what}</p>
        <Link className="btn secondary" to="/" replace>
          Vai alle visite
        </Link>
      </main>
    </>
  );
}
