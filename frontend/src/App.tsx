// Struttura dell'applicazione: accesso, barra di navigazione, pagine.
import { useQueryClient } from "@tanstack/react-query";
import { BookOpen, Ellipsis, GalleryVerticalEnd, House, Plus, Search } from "lucide-react";
import { useEffect } from "react";
import { Link, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { useGet } from "./api/hooks";
import type { AuthState } from "./api/types";
import { Loading } from "./components/ui";
import ApiPage from "./pages/ApiPage";
import Collections, { CollectionPage } from "./pages/Collections";
import Diary from "./pages/Diary";
import EntityForm, { NewChooser } from "./pages/EntityForm";
import EntityPage from "./pages/EntityPage";
import Explore from "./pages/Explore";
import Home from "./pages/Home";
import Login from "./pages/Login";
import Settings from "./pages/Settings";
import Sources from "./pages/Sources";
import VisitPage from "./pages/VisitPage";

const PAGES = [
  { to: "/", label: "Home", icon: House },
  { to: "/esplora", label: "Esplora", icon: Search },
  { to: "/collezioni", label: "Collezioni", icon: GalleryVerticalEnd },
  { to: "/diario", label: "Diario", icon: BookOpen },
];

export default function App() {
  const auth = useGet<AuthState>("/api/auth/state");
  const queryClient = useQueryClient();
  const { pathname } = useLocation();

  useEffect(() => {
    const onLocked = () => queryClient.invalidateQueries({ queryKey: ["/api/auth/state"] });
    window.addEventListener("artesia:accesso-richiesto", onLocked);
    return () => window.removeEventListener("artesia:accesso-richiesto", onLocked);
  }, [queryClient]);

  // le graffe servono: nei browser recenti scrollTo restituisce una Promise, che React non deve ricevere
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);

  if (auth.isPending) return <Loading />;
  // se ARTESIA non risponde si mostrano comunque le pagine: il service worker ne conserva i dati
  if (auth.data && !auth.data.authenticated) return <Login />;

  return (
    <>
      <header className="topbar">
        <Link to="/" className="brand">
          ARTESIA
        </Link>
        <nav aria-label="Principale">
          {PAGES.map((page) => (
            <NavLink key={page.to} to={page.to} end={page.to === "/"}>
              {page.label}
            </NavLink>
          ))}
          <NavLink to="/fonti">Fonti</NavLink>
          <NavLink to="/impostazioni">Impostazioni</NavLink>
        </nav>
        <Link to="/nuovo" className="btn primary">
          <Plus size={18} /> Aggiungi
        </Link>
      </header>

      <main key={pathname.split("/")[1]}>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/esplora" element={<Explore />} />
          <Route path="/scheda/:id" element={<EntityPage />} />
          <Route path="/scheda/:id/modifica" element={<EntityForm />} />
          <Route path="/nuovo" element={<NewChooser />} />
          <Route path="/nuovo/:kind" element={<EntityForm />} />
          <Route path="/collezioni" element={<Collections />} />
          <Route path="/collezioni/:id" element={<CollectionPage />} />
          <Route path="/diario" element={<Diary />} />
          <Route path="/diario/:id" element={<VisitPage />} />
          <Route path="/fonti" element={<Sources />} />
          <Route path="/impostazioni" element={<Settings />} />
          <Route path="/impostazioni/api" element={<ApiPage />} />
          <Route
            path="*"
            element={
              <p>
                Questa pagina non esiste. <Link to="/">Torna alla Home</Link>
              </p>
            }
          />
        </Routes>
      </main>

      <nav className="tabbar" aria-label="Principale">
        {[...PAGES, { to: "/impostazioni", label: "Altro", icon: Ellipsis }].map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} end={to === "/"}>
            <Icon size={22} aria-hidden="true" />
            {label}
          </NavLink>
        ))}
      </nav>
    </>
  );
}
